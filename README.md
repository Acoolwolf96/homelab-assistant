
# Homelab Assistant

A natural language AI assistant for querying and monitoring a self-hosted homelab infrastructure.

## What it does
- Ask questions in plain English about your homelab
- Queries live data from Proxmox VE (VMs, CPU, memory, disk)
- Queries live data from Kubernetes (nodes, pods, deployments)
- Uses a local LLM (TinyLlama via Ollama) to interpret and summarize the data
- Mobile-friendly web UI accessible over Tailscale

## Stack
- **Backend**: FastAPI (Python)
- **LLM**: TinyLlama running locally via Ollama
- **Infrastructure APIs**: Proxmox VE REST API, kubectl
- **Frontend**: Vanilla HTML/CSS/JS

## Setup
1. Clone the repo
2. Create a `.env` file based on the variables in `main.py`
3. Install dependencies: `pip install -r requirements.txt`
4. Install Ollama and pull the model: `ollama pull tinyllama`
5. Run: `uvicorn main:app --host 0.0.0.0 --port 8000`

## Environment Variables
PROXMOX_HOST=
PROXMOX_USER=
PROXMOX_PASSWORD=
PROXMOX_NODE=