# Contributing to NatHUD

Contributions, bug reports, and pull requests are welcome!

## Development Setup

```powershell
git clone https://github.com/NatOdUa/NatHUD.git
cd NatHUD
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
```

## Running Tests

Before submitting a pull request, verify both Python and browser-extension test suites pass:

```powershell
python -m unittest discover -p "test_*.py" -v
node browser_extension/test_audit_nav_guard.cjs
node browser_extension/test_live_seek_regression.cjs
node browser_extension/test_page_op.cjs
node browser_extension/test_readback_worker.cjs
```

## Code Guidelines

- Never store credentials, tokens, or plain-text passwords in `config.json` or committed fixtures.
- Preserve Win32 / PyQt6 resize performance (do not trigger heavy shadow/blur invalidations on every `WM_SIZING` tick).
- All playback seek/volume changes must verify actual player readback rather than emitting blind acknowledgements.
