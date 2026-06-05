# AI Chatbot

A professional SaaS-style AI chatbot web app built with Flask, HTML, CSS, and vanilla JavaScript.

## Features

- Provider switcher for OpenAI, Google Gemini, and xAI Grok
- Paste your own API key inside the app
- Streaming responses
- Chat history saved locally
- System prompt customization
- Dark/light mode
- Markdown rendering and code highlighting
- Copy response button
- Regenerate response button
- New chat and delete chat
- Stop generation
- Execution time display
- Token usage display
- Voice input
- File upload support, including PDF text extraction
- Export chat as TXT or PDF

## Project Structure

```
ai_chatbot_project/
├── app.py
├── requirements.txt
├── .env.example
├── README.md
├── backend/
│   ├── __init__.py
│   ├── file_utils.py
│   ├── llm.py
│   ├── pdf_utils.py
│   └── text_utils.py
├── static/
│   ├── app.js
│   └── style.css
└── templates/
    └── index.html
```

## Setup

1. Create and activate a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Copy `.env.example` to `.env` and edit it if needed.
4. Run the app:

```bash
python app.py
```

5. Open the browser at:

```bash
http://127.0.0.1:5000
```

## Provider Notes

### OpenAI
Uses the Chat Completions API endpoint.

### Gemini
Uses `generateContent` for normal responses and `streamGenerateContent` for streaming.

### xAI / Grok
Uses the OpenAI-compatible `/v1/chat/completions` endpoint.

## Important Security Note

API keys are stored only in the browser when the user chooses to save them locally. The Flask backend proxies requests to the selected provider so keys are not sent directly from the browser to the AI vendor.

## Customization

- Edit the sidebar defaults in `static/app.js`
- Adjust prompts and token limits in `app.py`
- Add more models in the `datalist` within `templates/index.html`

## Troubleshooting

- Make sure your API key matches the selected provider.
- Some models may require billing or access approval.
- If streaming appears unsupported for a model, the app can still fall back to a single response depending on provider behavior.

## License

For educational and demo use.
