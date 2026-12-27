"""Mac creator links. Shared by the native dashboard launcher and the OAuth flow.

This module deliberately needs only the standard library. The app can open
creator sites even while MLX is starting. Profile selection uses directory
metadata only, never Brave's internal files or login state.
"""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import errno
import time
from urllib.parse import urlsplit

SUPPORT = Path.home() / "Library/Application Support"
PREFERENCE = SUPPORT / "ClipForge/creator-browser.json"
PROFILES = SUPPORT / "BraveSoftware/Brave-Browser"
def brave_location():
    locations = (Path("/Applications/Brave Browser.app"), Path.home()/"Applications/Brave Browser.app")
    return next((p for p in locations if (p/"Contents/MacOS/Brave Browser").is_file()), locations[0])


BRAVE = brave_location()
SYSTEM = "system"
RECOVER = "Choose a browser in Settings → Creator browser."
MISSING = "The saved Brave profile is unavailable or has been replaced. " + RECOVER
DASHBOARDS = {
    "youtube": "https://studio.youtube.com/",
    "youtube-upload": "https://www.youtube.com/upload",
    "twitch": "https://dashboard.twitch.tv/",
    "instagram": "https://www.instagram.com/",
    "tiktok": "https://www.tiktok.com/tiktokstudio/upload",
}


# Only applications in standard installation paths, never browser data.
APPS = {name: Path('/Applications')/(name+'.app') for name in
        ('Safari','Google Chrome','Microsoft Edge','Firefox','Vivaldi','Opera','Arc')}


def installed():
    return [name for name,path in APPS.items() if path.is_dir()]


def create_profile():
    """Invoke Brave's own Add Profile menu. Never create a profile directory."""
    if safari_work() is not None:
        raise BrowserError("Use a named Safari work window.")
    if not _installed():
        raise BrowserError('Install Brave Browser in Applications first.')
    script = """tell application "Brave Browser" to activate
delay 0.5
tell application "System Events"
    tell process "Brave Browser"
        set frontmost to true
        tell menu 1 of menu bar item "Profiles" of menu bar 1
            repeat with labelText in {"Add Profile…", "Add Profile...", "Add Profile", "Add New Profile", "Add new profile", "Add new profile…"}
                if exists menu item (contents of labelText) then
                    click menu item (contents of labelText)
                    return
                end if
            end repeat
            error "Use the Profiles menu"
        end tell
    end tell
end tell"""
    try:
        subprocess.run(['/usr/bin/osascript','-e',script],timeout=30,check=True,capture_output=True)
    except (OSError,subprocess.SubprocessError):
        raise BrowserError('Brave could not open the dialog automatically. In Brave, use Profiles → Add Profile. Return here when done. The list refreshes automatically.') from None


class BrowserError(Exception):
    pass


def safari_work():
    try:
        names = json.loads(PREFERENCE.with_name("safari-work.json").read_text())
    except FileNotFoundError:
        return None
    except (ValueError, OSError):
        return {}
    if not isinstance(names, list):
        return {}
    return {"Safari:"+n: "Safari · "+n for n in names
            if isinstance(n,str) and re.fullmatch(r"[\w-][\w -]{0,47}",n)
            and not re.search("personal|default|private",n,re.I)}


def _identity(folder):
    if isinstance(folder,str) and folder.startswith("Safari:"):
        if folder in (safari_work() or {}):
            return folder
        raise BrowserError("Select a configured Safari work window.")
    if not isinstance(folder, str) or not re.fullmatch(r"Default|Profile [1-9][0-9]{0,5}", folder):
        raise BrowserError("Invalid Brave profile. " + RECOVER)
    try:
        meta = (PROFILES / folder).lstat()
    except OSError:
        raise BrowserError(MISSING) from None
    if not stat.S_ISDIR(meta.st_mode):
        raise BrowserError(MISSING)
    # A deleted profile may be recreated under the same folder name.
    return f"{folder}:{meta.st_ino}:{int(getattr(meta, 'st_birthtime', 0))}"


def _installed():
    return (BRAVE / "Contents/MacOS/Brave Browser").is_file()


def _load():
    try:
        data = json.loads(PREFERENCE.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError
        if not isinstance(data.get("selected"), str) or not isinstance(data.get("aliases"), dict):
            raise ValueError
        if not all(isinstance(v, str) for v in data["aliases"].values()):
            raise ValueError
        return data
    except FileNotFoundError:
        return {"version": 1, "selected": SYSTEM, "aliases": {}}
    except (OSError, ValueError):
        raise BrowserError("Cannot read the creator browser preference. " + RECOVER) from None


def _selected(data):
    folder = data["selected"]
    if folder.startswith("Safari:"):
        if _identity(folder) != data.get("identity"):
            raise BrowserError("Select the Safari work window again.")
        return folder
    if safari_work() is not None:
        raise BrowserError("Choose a named Safari work window.")
    if folder == SYSTEM:
        return SYSTEM
    if folder in APPS:
        if folder not in installed():
            raise BrowserError(folder+' is no longer installed. Connect a browser profile again.')
        return folder
    if not _installed():
        raise BrowserError("Brave is unavailable in Applications. " + RECOVER)
    if _identity(folder) != data.get("identity"):
        raise BrowserError(MISSING)
    return folder


def _label(data):
    if data["selected"].startswith("Safari:"):
        return (safari_work() or {}).get(data["selected"],"Unavailable Safari profile")
    if data["selected"] == SYSTEM:
        return "System browser"
    if data["selected"] in APPS:
        return data["selected"]
    alias = data["aliases"].get(data.get("identity"))
    return "Brave · " + (alias or data["selected"])


def current():
    """Return a safe UI description, including a recoverable configuration error."""
    try:
        data = _load()
        _selected(data)
        return {"selected": data["selected"], "label": _label(data), "problem": ""}
    except BrowserError as exc:
        return {"selected": "", "label": "Browser unavailable", "problem": str(exc)}


def choices():
    state = current()
    work = safari_work()
    if work is not None:
        return {**state,"choices":[{"id":k,"label":v,"alias":""} for k,v in work.items()]}
    options = [{"id": SYSTEM, "label": "System browser"}]
    if _installed():
        try:
            aliases = _load()["aliases"]
        except BrowserError:
            aliases = {}
        # macOS may restrict directory listings. Probe standard profile folder
        # names, without reading a single file within a browser profile.
        try:
            names = sorted((p.name for p in PROFILES.iterdir() if re.fullmatch(r"Default|Profile [1-9][0-9]{0,5}",p.name)),
                           key=lambda n:0 if n=="Default" else int(n.split()[1]))
        except OSError:
            names = ["Default", *(f"Profile {n}" for n in range(1, 101))]
        if state["selected"] not in ("", SYSTEM) and state["selected"] not in names:
            names.append(state["selected"])
        for name in names:
            try:
                key = _identity(name)
            except BrowserError:
                continue
            alias = aliases.get(key)
            label = f"{alias} ({name})" if alias else name
            options.append({"id": name, "label": "Brave · " + label, "alias": alias or ""})
    return {**state, "choices": options}


def select(folder, alias=None):
    try:
        aliases = _load()["aliases"]
    except BrowserError:
        # Only an explicit selection repairs a damaged preference.
        aliases = {}
    data = {"version": 1, "selected": folder, "aliases": aliases}
    if folder != SYSTEM:
        data["identity"] = _identity(folder)
        if alias is not None:
            label = alias.strip()
            if len(label) > 48 or (label and not label.isprintable()):
                raise BrowserError("Choose a profile name of up to 48 characters.")
            if label:
                aliases[data["identity"]] = label
            else:
                aliases.pop(data["identity"], None)
    _selected(data)
    temp = None
    try:
        PREFERENCE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=PREFERENCE.parent,
                                         prefix=".creator-browser-", delete=False) as handle:
            temp = Path(handle.name)
            json.dump(data, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, PREFERENCE)
    except OSError:
        raise BrowserError("Could not save the creator browser. Check storage and try again.") from None
    finally:
        if temp:
            temp.unlink(missing_ok=True)
    return choices()


def bind_profile(folder):
    # Keep the selected profile stable even if the global default changes.
    data = _load()
    if folder is None or folder == data['selected']:
        _selected(data)
        return data
    route = {'selected': folder, 'aliases': data.get('aliases', {})}
    if folder != SYSTEM:
        route['identity'] = _identity(folder)
    _selected(route)
    return route


def _launch(url, expected=None, route=None):
    data = _load() if route is None else route
    folder = _selected(data)
    if expected is not None and folder != expected:
        raise BrowserError("The creator browser changed. Reopen this review before continuing.")
    if folder.startswith("Safari:"):
        script = """on run argv
set targetName to item 1 of argv
set answer to display dialog ("Paste this link only in the Safari work window named “" & targetName & "”. Check the active account before continuing.") with title "ClipForge" buttons {"Cancel", "Copy link"} default button "Copy link" cancel button "Cancel" giving up after 60
if gave up of answer then error "Cancelled"
end run"""
        try:
            subprocess.run(["/usr/bin/osascript","-e",script,folder[7:]],check=True,timeout=65,capture_output=True)
            subprocess.run(["/usr/bin/pbcopy"],input=url.encode(),check=True,timeout=5)
        except (OSError,subprocess.SubprocessError):
            raise BrowserError("Link copy cancelled or unavailable. Try again in the named Safari window.") from None
        return {"label":_label(data)}
    command = ["/usr/bin/open"]
    if folder in APPS:
        command.extend(["-a",str(APPS[folder])])
    elif folder != SYSTEM:
        # Pass the URL to this profile's command line. A normal open -a URL
        # can route the navigation to the most recently active profile.
        command.extend(["-n", "-a", str(BRAVE), "--args", "--profile-directory=" + folder,
                        "--ignore-profile-directory-if-not-exists", "--new-window"])
    # Only retry a failed spawn. Once macOS accepted a launch, repeating it
    # could create duplicate OAuth windows or manual upload tabs.
    for attempt in range(2):
        if _selected(data) != folder:
            raise BrowserError(MISSING)
        try:
            subprocess.run([*command, url], check=True, timeout=12,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            break
        except (OSError, subprocess.SubprocessError) as exc:
            if not attempt and getattr(exc, "errno", None) in (errno.EAGAIN, errno.EINTR, errno.ETXTBSY):
                time.sleep(.4)
                continue
            raise BrowserError("Could not open the selected creator browser. Open it once and retry. " + RECOVER) from None
    return {"label": _label(data)}


def open_dashboard(provider, expected=None):
    if provider not in DASHBOARDS:
        raise BrowserError("Unsupported creator site.")
    return _launch(DASHBOARDS[provider], expected)


def open_google_consent(url, route=None):
    # Only the internal OAuth implementation builds this address. The native
    # bridge accepts provider IDs, never arbitrary URLs or Google login data.
    target = urlsplit(url)
    if (target.scheme, target.netloc, target.path) != ("https", "accounts.google.com", "/o/oauth2/v2/auth"):
        raise BrowserError("Unexpected sign-in address.")
    return _launch(url, route=route)


if __name__ == "__main__":
    try:
        match sys.argv[1:]:
            case ["choices"]:
                result = choices()
            case ["select", folder]:
                result = select(folder)
            case ["label", folder, alias]:
                if _selected(_load()) != folder or folder == SYSTEM:
                    raise BrowserError("Refresh and select your Brave profile again.")
                result = select(folder, alias)
            case ["open", provider]:
                result = open_dashboard(provider)
            case ["open", provider, expected]:
                result = open_dashboard(provider, expected)
            case _:
                raise BrowserError("Unknown browser action.")
        print(json.dumps(result))
    except BrowserError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
