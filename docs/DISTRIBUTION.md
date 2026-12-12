# Giving the tool to users who do not have Python

Two ways, both from this repository. Neither changes the program or the database.

| | Web link (Streamlit Community Cloud) | Portable Windows download |
|---|---|---|
| What the user does | opens a link in any browser (PC, Mac, phone) | unzips one file, double-clicks *Start Oman Feasibility Tool* |
| Works offline | no | yes |
| Saved projects and database edits | shared by everyone using the link, and reset when the app restarts (download projects to keep them) | kept in `app\data_store` on that computer |
| Updates | automatic on every push to the deployed branch | users download a new zip and copy `app\data_store` across |
| Size | none | about 250 MB zip |

## 1. Web link (recommended for the class and the examiners)
The repository can stay **private**; only the app is made public.
1. Go to https://share.streamlit.io and sign in with GitHub (account `abdul9907`). Allow access to
   private repositories when asked.
2. *Create app* → *Deploy a public app from GitHub*: repository `abdul9907/oman-feasibility-tool`,
   branch `master`, main file `Home.py`. Under *Advanced settings* choose **Python 3.12** (the version the
   test suite and the Windows build use). Optional: under *Secrets* add `ANTHROPIC_API_KEY = "sk-ant-..."`
   for the Claude chat; without it the AI features run offline.
3. Deploy (first build takes a few minutes). Then *Share* → set the app to **public** so anyone with the
   link can open it without signing in (an app from a private repository starts private).
4. Send the `https://<name>.streamlit.app` link.

Notes: `requirements.txt` and `packages.txt` (system libraries for the optional OCR) are read by the
platform. The Oman database is rebuilt from `ofa/data/seed/oman_parameters.json` on every start, so the
published data can never be lost; projects saved on the hosted app are not permanent and are visible to
other users of the link, so users should download their project file from *Saved projects*. An app with no
visitors goes to sleep and wakes on the next visit after a short wait.

## 2. Portable Windows download (offline, no installation)
Build it on any computer with Python 3.10+ (it downloads the official python.org Windows build from
NuGet and Windows wheels from PyPI; nothing is compiled):
```bash
python packaging/build_windows_portable.py      # -> dist/OmanFeasibilityTool-Windows-x64.zip
```
The packages are pinned to `packaging/requirements-lock.txt`, the exact versions the test suite passed
with. The zip holds `python/` (Python 3.12 and the packages), `app/` (every file tracked by git: program,
seed database, samples, docs), `Start Oman Feasibility Tool.bat` and `README-FIRST.txt`. The start file
uses only the Python in the folder (it ignores any other Python or Anaconda on the computer), serves the
app on 127.0.0.1 only, picks a free port and opens the browser. OCR of scanned PDF pages is not included
(it needs ~150 MB more); PDFs with a text layer are read as usual.

Share the zip through OneDrive/Google Drive, or attach it to a GitHub release (a release of a private
repository is only visible to its collaborators).

`launch.py` also works on macOS and Linux where Python and `requirements.txt` are installed:
`python launch.py`. Mac users without Python should use the web link.
