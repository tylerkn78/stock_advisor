# AXIOM — AI Equity Terminal

Access at **http://192.168.68.61:5000**

---

## Setup

Upload the folder to your server, then:

```bash
cd stock_advisor

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run
python app.py
```

---

## Run on Boot (systemd)

Create `/etc/systemd/system/axiom.service`:

```ini
[Unit]
Description=AXIOM Stock Advisor
After=network.target

[Service]
User=YOUR_USER
WorkingDirectory=/path/to/stock_advisor
ExecStart=/path/to/stock_advisor/venv/bin/gunicorn -w 2 -b 0.0.0.0:5000 app:app
Restart=on-failure
Environment=OLLAMA_URL=http://localhost:11434

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable axiom
sudo systemctl start axiom
```

---

## Updating Files

When you upload new files to the server:

```bash
source /path/to/stock_advisor/venv/bin/activate
pip install -r requirements.txt   # only needed if requirements changed
sudo systemctl restart axiom
```

---

## Environment Variables

| Variable     | Default                  | Description                    |
|--------------|--------------------------|--------------------------------|
| `OLLAMA_URL` | `http://localhost:11434` | Base URL of your Ollama server |

---

## Notes
- Data from Yahoo Finance — free, may have occasional gaps
- AI quality depends on your model — larger models reason better
- Not financial advice
