import {memo} from 'react';

// Build the fine contours once. Each theme supplies its own ink, mist and sun.
function ridge(points:number[], roughness:number) {
  const line = points.map((height,i) => {
    if (!i) return 'M0 '+height;
    const prev = points[i-1];
    const path = [];
    for (let step=1;step<=30;step++) {
      const x = (i-1)*30+step;
      const ripple = Math.sin(x*.27)+Math.sin(x*.67)*.54+Math.cos(x*2.27)*.41;
      path.push('L'+x+' '+(prev+(height-prev)*step/30+roughness*ripple).toFixed(1));
    }
    return path.join('');
  });
  return line.join('')+'V140H0Z';
}

const hills = [
  ridge([108,101,104,98,80,84,74,78,64,71,56,68,58,45,57,69,56,39,42,51,44,30,40],1.5),
  ridge([116,111,103,99,92,83,90,77,81,73,68,42,59,71,81,78,68,52,60,73,64,58,71],2.2),
  ridge([130,129,112,111,103,91,98,92,81,92,87,80,72,79,80,68,56,64,47,43,26,44,49],1.8),
  ridge([140,132,126,116,119,108,98,105,98,101,92,103,93,84,93,84,77,83,70,53,66,53,44],1.4),
];
// Stitch the trunks to the slope so the drawing scales without vertical gaps.
const pines = Array.from({length:112},(_,i)=>{
  const x=308+i*3.2;
  const y=136-(x-308)*.17+Math.sin(x*.046)*4+Math.sin(x*.092)*2;
  const h=3+Math.pow((x-308)/360,2)*(18+11*Math.cos(i*41.6)+7*Math.sin(i*2.91));
  const trunk='M'+x.toFixed(1)+' '+(y-h).toFixed(1);
  const side=(dir:number)=>[.32,.24,.56,.45,.76,.61,1].map((k,j)=>{
    const spread=h*k*(j%2 ? .07 : .24);
    return 'L'+(x+dir*spread).toFixed(1)+' '+(y-h+k*h).toFixed(1);
  });
  return trunk+side(1).join('')+'v60h-7v-60'+side(-1).reverse().join('')+'Z';
}).join('');

export default memo(function Skyline(){
  return <svg className="skyline" viewBox="0 0 660 138" preserveAspectRatio="none" aria-hidden="true">
    <defs>
      <linearGradient id="haze" x2="0" y2="1">
        <stop stopColor="currentColor" stopOpacity=".96"/>
        <stop offset="1" stopColor="currentColor" stopOpacity=".24"/>
      </linearGradient>
      <linearGradient id="edge">
        <stop stopColor="white" stopOpacity="0"/>
        <stop offset=".42" stopColor="white"/>
        <stop offset=".82" stopColor="white"/>
        <stop offset="1" stopColor="white" stopOpacity="0"/>
      </linearGradient>
      <mask id="sky-fade"><rect width="660" height="138" fill="url(#edge)"/></mask>
      <pattern id="etch" width="3" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(27)">
        <path d="M0 0v4" stroke="currentColor" strokeOpacity=".23"/>
      </pattern>
    </defs>
    <g mask="url(#sky-fade)">
      <circle cx="426" cy="40" r="24" fill="var(--sun)"/>
      <path d="M222 41q6 -1 10 4 4 -6 12 -6m13 -10q4 0 7 3 3 -4 8 -4m-15 22q3 -1 6 2 3 -4 7 -4" fill="none" stroke="currentColor" strokeLinecap="round"/>
      {hills.map((d,i)=><g key={i}>
        <path d={d} fill="var(--paper)"/>
        <path d={d} fill="url(#haze)" opacity={.25+.21*i}/>
        <path d={d} fill="url(#etch)" opacity={.3+i*.16}/>
      </g>)}
      <path fill="currentColor" opacity=".45" d="M52 139Q124 122 194 123T355 126Q468 106 556 125T660 113V140Z"/>
      <path fill="currentColor" opacity=".78" d={pines}/>
    </g>
  </svg>;
});
