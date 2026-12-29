"""Create disposable Windows settings before importing any Studio module."""
import os
import tempfile

_profile = tempfile.TemporaryDirectory(prefix="studio_profile_", ignore_cleanup_errors=True)
for var, rel in (("USERPROFILE", ""), ("HOME", ""), ("LOCALAPPDATA", "Local"), ("APPDATA", "Roaming")):
    path = os.path.join(_profile.name, rel)
    os.makedirs(path, exist_ok=True)
    os.environ[var] = path
for name in list(os.environ):
    if name.upper().startswith("ONEDRIVE") or name.upper().endswith("_API_KEY") or name in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN"):
        os.environ.pop(name)
