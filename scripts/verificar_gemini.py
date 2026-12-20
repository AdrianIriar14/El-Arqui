"""Comprueba que GEMINI_API_KEY funciona y lista los modelos disponibles."""
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
clave = os.getenv("GEMINI_API_KEY")
print(f"¿Clave cargada?: {clave is not None}")
if clave:
    for modelo in genai.Client(api_key=clave).models.list():
        if "generateContent" in (modelo.supported_actions or []):
            print(f"Modelo disponible: {modelo.name}")
