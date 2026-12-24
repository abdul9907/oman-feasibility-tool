Oman Industrial Feasibility Assistant - portable Windows version
================================================================

Nothing to install: Python and every package the tool needs are inside this folder.

Start
  1. Extract the zip (right-click > Extract All...). Do not run it from inside the zip.
     Extract it to a folder you can write to, such as Documents or Desktop
     (not C:\Program Files).
  2. Open the OmanFeasibilityTool folder and double-click
     "Start Oman Feasibility Tool".
  3. A black window opens and, after up to a minute the first time, the tool opens
     in your web browser. Keep the black window open while you use the tool.
     Close it to stop the tool.
  If Windows shows "Windows protected your PC", click "More info" > "Run anyway"
  (the start file is not signed by a publisher).

Your data
  - The Oman database and the three sample projects are included.
  - Projects you save, and your edits to the Oman database, are kept in
    app\data_store inside this folder. They stay there between uses.
  - To move to a newer version of the tool, copy the app\data_store folder from
    the old folder into the app folder of the new one. You can also download each
    project as a file on the "Saved projects" page and upload it again.

AI assistant
  Works offline without a key. To use Claude, paste an API key on the AI assistant
  page (kept for that session only), or create app\.streamlit\secrets.toml from
  app\.streamlit\secrets.toml.example.

The tool runs on this computer only (address 127.0.0.1); nothing is shared on the
network. Not included: OCR of scanned PDF pages (PDFs with a text layer are read).
