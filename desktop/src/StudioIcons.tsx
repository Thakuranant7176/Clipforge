const paths = {
  check:'m4 12 5 5L20 6',
  models:'M12 2 2 7l10 5 10-5zM2 12l10 5 10-5M2 17l10 5 10-5',
  home:'M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z',
  clips:'M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1ZM7 3v18M17 3v18M3 8h4m-4 8h4m10-8h4m-4 8h4M10 9l4 3-4 3z',
  music:'M9 17V5l12-2v12M9 9l12-2M9 17.5a3.5 2.5 0 1 1-7 0 3.5 2.5 0 1 1 7 0ZM21 15.5a3.5 2.5 0 1 1-7 0 3.5 2.5 0 1 1 7 0Z',
  trends:'m2 18 7-7 4 4L22 6m-7 0h7v7',
  upload:'M12 15V3m-5 5 5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  social:'M9 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0Zm12-7a3 3 0 1 1-6 0 3 3 0 1 1 6 0Zm0 14a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM8.6 10.5l6.8-4M8.6 13.5l6.8 4',
  activity:'M2 12h5l3-8 4 16 3-8h5',
  settings:'m9 4 1-2h4l1 2 2 1 2-.2 2 3.5-1.3 1.9v3.6l1.3 1.9-2 3.5-2-.2-2 1-1 2h-4l-1-2-2-1-2 .2-2-3.5 1.3-1.9v-3.6L3 8.3l2-3.5L7 5zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0Z',
  folder:'M3 7V5a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM3 10h18',
  sliders:'M3 6h4m4 0h10M3 18h10m4 0h4M11 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM17 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
  grip:'M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01',
  up:'m6 15 6-6 6 6',
  down:'m6 9 6 6 6-6', arrow:'M4 12h16m-6-6 6 6-6 6',
  link:'M10 14a5 5 0 0 0 7.1 0l3-3a5 5 0 1 0-7.1-7.1l-1.6 1.6M14 10a5 5 0 0 0-7.1 0l-3 3A5 5 0 1 0 11 20.1l1.6-1.6',
  live:'M8 7a7 7 0 0 0 0 10m8-10a7 7 0 0 1 0 10M5 4a11 11 0 0 0 0 16M19 4a11 11 0 0 1 0 16M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
  file:'M4 4a2 2 0 0 1 2-2h8l6 6v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2zM14 2v6h6M9 11l5 3-5 3z',
  frame:'M3 9V4h5m8 0h5v5m0 6v5h-5m-8 0H3v-5M8 8h8v8H8z',
  export:'M12 3v12M7 10l5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  spark:'M10 4Q10 12 2 13q8 1 8 9 1-8 9-9-8-1-9-9ZM19 2v6m-3-3h6',
  edit:'m4 16 12-12a2.8 2.8 0 0 1 4 4L8 20l-5 1zM14 6l4 4',
  play:'M7 4 20 12 7 20Z', search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6',
};
export function Icon({name,size=18}:{name:keyof typeof paths;size?:number}){
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" stroke="currentColor" fill={name==='play'?'currentColor':'none'} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>;
}

export function Mark(){
  return <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
    <path fill="currentColor" d="M29 8.5 23 12A8.5 8.5 0 1 0 23 20L29 23.5A15.4 15.4 0 1 1 29 8.5Z"/>
    <path fill="var(--sun)" d="M13.5 10.5 23 16 13.5 21.5Z"/>
  </svg>;
}
