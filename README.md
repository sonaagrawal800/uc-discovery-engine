# UC repeat-booking discovery engine (Streamlit)

A free, public front end for the discovery engine. It reads the coded posts from the engine's Google Sheet and offers three tabs:

- **Ask a question:** identifies, quantifies and compares the opportunity areas linked to any question (computed in code), plus a written answer from an AI that may only use the retrieved posts and the computed numbers. Cited sources are verified.
- **Opportunity scorecard:** every theme ranked, with raw vs bias-corrected shares, share among satisfied customers, outside-app signal, link to non-return, metric lever and fit with the brief. Filter by service.
- **Evidence and method:** what the data contains, how both biases are handled, and how the engine works.

The n8n workflow still collects and codes new posts. This app only reads the results, so it keeps working after the n8n trial ends.

## Deploy for free on Streamlit Community Cloud

1. **Share the Google Sheet read-only:** Share → General access → *Anyone with the link* → *Viewer*.
2. **Note three values from the sheet's address bar:** the Sheet ID (between `/d/` and `/edit`), and the number after `gid=` when the `coded_items` tab is open, and when the `opportunities` tab is open.
3. **Put the code on GitHub:** create a new public repository and upload every file in this folder, including the `.streamlit` folder. Do not upload real keys.
4. **Create the app:** go to share.streamlit.io, sign in with GitHub, choose *Create app* → your repository, branch `main`, main file `app.py`.
5. **Add secrets:** open *Advanced settings* → *Secrets* and paste the contents of `secrets.toml.example` with your real values.
6. **Deploy.** Your link looks like `https://your-app-name.streamlit.app`.

## Good to know

- Free apps sleep after a period without visitors; the first visitor clicks *Yes, get this app back up* and waits about a minute.
- Data refreshes from the sheet every 10 minutes.
- Questions are limited to one every 20 seconds per visitor, and identical questions are answered from cache, to stay inside Groq's free allowance.
- Without `GROQ_API_KEY` the app still works: the computed comparison, scorecard and evidence tabs need no AI.
