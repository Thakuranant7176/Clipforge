import {useEffect, useState} from 'react';
import {invoke} from '@tauri-apps/api/core';

export type CreatorRoute = {selected: string; label: string; problem: string};
type BrowserOptions = CreatorRoute & {choices: {id: string; label: string; alias?: string}[]};
type Props = {inline?: boolean; onSaving?: (value: boolean) => void};
const sites = [
  ['youtube', 'YouTube Studio'], ['instagram', 'Instagram'],
  ['tiktok', 'TikTok Studio'], ['twitch', 'Twitch Dashboard'],
];

export default function CreatorBrowser({inline=false, onSaving}: Props) {
  const [route, setRoute] = useState<BrowserOptions>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [status, setStatus] = useState('');
  const [alias, setAlias] = useState<string>();

  useEffect(() => {
    let active = true;
    invoke<BrowserOptions>('creator_browser_options')
      .then(value => { if (active) setRoute(value); })
      .catch(reason => { if (active) setError(String(reason)); });
    const refresh=()=>{if(active)void invoke<BrowserOptions>('creator_browser_options').then(value=>{if(active)setRoute(value);}).catch(()=>{});};
    window.addEventListener('focus',refresh);
    return () => { active = false; window.removeEventListener('focus',refresh); };
  }, []);

  async function update(folder?: string, name?: string) {
    setBusy(true);
    onSaving?.(true);
    setError('');
    setStatus('');
    try {
      const result = folder
        ? await invoke<BrowserOptions>('select_creator_browser', {folder, alias: name ?? null})
        : await invoke<BrowserOptions>('creator_browser_options');
      setRoute(result);
      setAlias(undefined);
      if (folder) setStatus('Saved for ClipForge on this Mac.');
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
      onSaving?.(false);
    }
  }

  async function visit(provider: string) {
    setBusy(true);
    setError('');
    setStatus('');
    try {
      await invoke('open_platform', {provider, expected: route?.selected});
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }

  const profile = route?.choices.find(item => item.id === route.selected && item.id !== 'system');
  const picker = <>
    <div className="browser-choice">
      <label>{inline ? 'Creator browser' : 'Open creator sites in'}
        <select value={route?.selected || ''} disabled={!route || busy}
                onChange={event => void update(event.target.value)}>
          {!route?.selected && <option disabled value="">Choose a browser</option>}
          {route?.choices.map(item =>
            <option key={item.id} value={item.id}>{item.id === 'system' ? 'Default browser' : item.label}</option>)}
        </select>
      </label>
      {inline && profile &&
        <button className="text-button" disabled={busy} onClick={() => void visit('youtube')}>Check in YouTube Studio</button>}
      {profile && !profile.id.startsWith('Safari:') && alias === undefined &&
        <button className="text-button" disabled={busy} onClick={() => setAlias(profile.alias || '')}>
          {profile.alias ? 'Edit label' : 'Name profile'}
        </button>}
      {alias===undefined &&
        <button className="text-button" disabled={busy} onClick={() => void update()}>Refresh</button>}
    </div>
    {profile && alias !== undefined && <form className="browser-choice profile-name"
      onSubmit={event => {event.preventDefault(); void update(profile.id, alias);}}>
      <label>Label in ClipForge
        <input autoFocus maxLength={48} value={alias} onChange={event => setAlias(event.target.value)} disabled={busy}/>
      </label>
      <button type="submit" className="secondary-button" disabled={busy}>Save label</button>
      <button type="button" className="text-button" disabled={busy} onClick={() => setAlias(undefined)}>Cancel</button>
    </form>}
    {(error || route?.problem) && <p role="alert">{error || route?.problem}</p>}
    {status && <span className="browser-saved" role="status">{status}</span>}
  </>;

  if (inline) return <div className="creator-browser setup-browser">
    {picker}
    <p>{profile
      ? 'Check that the right channel opens. Your login stays in your browser.'
      : 'Used for sign-in and posting. You can change this later in Settings.'}</p>
  </div>;

  return <details className="creator-browser disclosure panel">
    <summary>Creator browser <span>{route?.label}</span></summary>
    {picker}
    <p>Open a site to sign in or check your channel. Your logins stay in the browser.
      This choice applies only to ClipForge.
      {profile?.id.startsWith('Safari:')&&' Paste copied links into the matching Safari work window. ClipForge leaves the default window alone.'}</p>
    <div className="button-row">
      {sites.map(([provider, label]) =>
        <button key={provider} disabled={busy || !route?.selected || !!route.problem}
          className="secondary-button" onClick={() => void visit(provider)}>{label}</button>)}
    </div>
  </details>;
}
