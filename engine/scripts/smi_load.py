"""Load a trained model on Specialized Model Inference (pay per token, $0 idle).
Run with the cookbook venv (needs fireworks-ai). Usage: smi_load.py MODEL_ID
"""
import sys
from fireworks import Fireworks

model_id = sys.argv[1]
account = next(iter(Fireworks().accounts.list(page_size=1))).name.split("/")[-1]
client = Fireworks(account_id=account)
model = f"accounts/{account}/models/{model_id}"
dm = client.lora.load(model=model, serverless=True)
print("model:", model)
print("deployed_model_id:", dm.name.rsplit("/", 1)[-1])
print("state:", getattr(dm, "state", "?"))
