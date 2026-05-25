from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import subprocess
import requests
import os
import urllib3
from dotenv import load_dotenv

# Disable SSL warnings for self-signed Proxmox certs
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv()

app = FastAPI()

# =========================
# Environment Variables
# =========================
PROXMOX_HOST = os.getenv("PROXMOX_HOST")
PROXMOX_USER = os.getenv("PROXMOX_USER")
PROXMOX_PASSWORD = os.getenv("PROXMOX_PASSWORD")
PROXMOX_NODE = os.getenv("PROXMOX_NODE", "homelab")

# =========================
# Ollama Settings
# =========================
OLLAMA_MODEL = "tinyllama"
OLLAMA_URL = "http://localhost:11434/api/generate"

# =========================
# Kubernetes Helpers
# =========================
def run_kubectl(command: str) -> str:
    try:
        result = subprocess.run(
            f"kubectl {command} --kubeconfig /home/acoolwolf/.kube/config",
            shell=True,
            capture_output=True,
            text=True,
            timeout=10
        )
        return result.stdout.strip() or result.stderr.strip()
    except Exception as e:
        return f"kubectl error: {str(e)}"


# =========================
# Proxmox Helpers
# =========================
def get_proxmox_token():
    try:
        url = f"https://{PROXMOX_HOST}:8006/api2/json/access/ticket"
        print(f"[PROXMOX AUTH] Connecting to {url}")
        res = requests.post(
            url,
            data={"username": PROXMOX_USER, "password": PROXMOX_PASSWORD},
            verify=False,
            timeout=15
        )
        print(f"[PROXMOX AUTH] Status: {res.status_code}")
        res.raise_for_status()
        data = res.json()["data"]
        return data["ticket"], data["CSRFPreventionToken"]
    except Exception as e:
        print("[PROXMOX AUTH ERROR]", e)
        return None, None


def query_proxmox(path: str):
    ticket, _ = get_proxmox_token()
    if not ticket:
        return {"error": "Could not authenticate to Proxmox"}
    try:
        url = f"https://{PROXMOX_HOST}:8006/api2/json/{path}"
        print(f"[PROXMOX QUERY] {url}")
        res = requests.get(
            url,
            cookies={"PVEAuthCookie": ticket},
            verify=False,
            timeout=15
        )
        print(f"[PROXMOX QUERY] Status: {res.status_code}")
        res.raise_for_status()
        return res.json().get("data", {})
    except Exception as e:
        print("[PROXMOX QUERY ERROR]", e)
        return {"error": str(e)}


# =========================
# Intent Detection
# =========================
def determine_intent(question: str) -> str:
    q = question.lower()
    if any(w in q for w in [
        "pod", "deployment", "service", "node", "namespace",
        "cluster", "kubectl", "container", "crash", "running pods"
    ]):
        return "kubectl"
    if any(w in q for w in [
        "vm", "proxmox", "virtual machine", "host", "disk",
        "storage", "memory", "cpu", "ram"
    ]):
        return "proxmox"
    return "general"


# =========================
# Context Gathering
# =========================
def gather_context(question: str) -> str:
    intent = determine_intent(question)

    if intent == "kubectl":
        nodes = run_kubectl("get nodes --no-headers")
        pods = run_kubectl("get pods --all-namespaces --no-headers")

        # Parse nodes
        node_lines = [l for l in nodes.strip().split("\n") if l]
        node_summary = "\n".join([f"- {l.split()[0]}: status={l.split()[1]}" for l in node_lines if len(l.split()) >= 2])

        # Parse pods
        pod_lines = [l for l in pods.strip().split("\n") if l]
        pod_summary = ""
        for l in pod_lines:
            parts = l.split()
            if len(parts) >= 4:
                pod_summary += f"- {parts[1]} (ns: {parts[0]}): {parts[3]}\n"

        return f"Kubernetes Nodes:\n{node_summary}\n\nKubernetes Pods:\n{pod_summary}"

    elif intent == "proxmox":
        vms = query_proxmox(f"nodes/{PROXMOX_NODE}/qemu")
        node_status = query_proxmox(f"nodes/{PROXMOX_NODE}/status")

        # Format VMs into readable text
        vm_summary = ""
        if isinstance(vms, list):
            for vm in vms:
                mem_used_gb = round(vm.get("mem", 0) / 1024**3, 2)
                mem_max_gb = round(vm.get("maxmem", 0) / 1024**3, 2)
                cpu_pct = round(vm.get("cpu", 0) * 100, 1)
                vm_summary += (
                    f"- {vm['name']} (vmid: {vm['vmid']}): "
                    f"status={vm['status']}, "
                    f"cpu={cpu_pct}%, "
                    f"memory={mem_used_gb}GB/{mem_max_gb}GB, "
                    f"uptime={vm.get('uptime', 0)}s\n"
                )
        else:
            vm_summary = str(vms)

        # Format host status
        mem = node_status.get("memory", {})
        mem_used_gb = round(mem.get("used", 0) / 1024**3, 2)
        mem_total_gb = round(mem.get("total", 0) / 1024**3, 2)
        mem_free_gb = round(mem.get("free", 0) / 1024**3, 2)
        cpu_pct = round(node_status.get("cpu", 0) * 100, 1)
        disk = node_status.get("rootfs", {})
        disk_free_gb = round(disk.get("free", 0) / 1024**3, 2)
        disk_total_gb = round(disk.get("total", 0) / 1024**3, 2)

        host_summary = (
            f"CPU usage: {cpu_pct}%\n"
            f"Memory: {mem_used_gb}GB used / {mem_total_gb}GB total / {mem_free_gb}GB free\n"
            f"Disk: {disk_free_gb}GB free / {disk_total_gb}GB total\n"
            f"Load average: {node_status.get('loadavg', [])}\n"
            f"Uptime: {node_status.get('uptime', 0)}s\n"
            f"PVE version: {node_status.get('pveversion', 'unknown')}"
        )

        return f"Proxmox VMs:\n{vm_summary}\nProxmox Host:\n{host_summary}"

    else:
        nodes = run_kubectl("get nodes")
        vms = query_proxmox(f"nodes/{PROXMOX_NODE}/qemu")
        vm_names = [v.get("name", "unknown") for v in vms] if isinstance(vms, list) else str(vms)
        return f"Kubernetes Nodes:\n{nodes}\n\nProxmox VMs: {vm_names}"


# =========================
# LLM Query (Ollama)
# =========================
def ask_llm(question: str, context: str) -> str:
    # Truncate context to avoid overwhelming the small model
    truncated_context = context[:800]

    prompt = f"""Homelab data:
{truncated_context}

Question: {question}
Answer in 2-3 sentences:"""

    try:
        res = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "num_predict": 200,
                    "temperature": 0.3
                }
            },
            timeout=120
        )
        result = res.json()
        print("\n========== OLLAMA RESPONSE ==========")
        print(result.get("response", result))
        print("=====================================\n")
        return result["response"].strip()
    except Exception as e:
        return f"LLM error: {str(e)}"


# =========================
# Request Schema
# =========================
class QuestionRequest(BaseModel):
    question: str


# =========================
# Routes
# =========================
@app.post("/ask")
def ask(req: QuestionRequest):
    context = gather_context(req.question)
    answer = ask_llm(req.question, context)
    return {"answer": answer, "context": context}


@app.get("/", response_class=HTMLResponse)
def serve_ui():
    with open("static/index.html") as f:
        return f.read()


# =========================
# Static Files
# =========================
app.mount("/static", StaticFiles(directory="static"), name="static")