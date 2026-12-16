import os
import sys
import json
import tkinter as tk
from tkinter import simpledialog

# Intentamos importar pywebview para mostrar el navegador web real (DeepSeek, ChatGPT, etc.)
try:
    import webview
except ImportError:
    print("Falta la librería 'pywebview'. Instálala ejecutando:")
    print("pip install pywebview")
    sys.exit(1)

# --- CONFIGURACIÓN ---
URL_POR_DEFECTO = "https://chat.deepseek.com"
ARCHIVO_CONFIG = "config_chatia.json"

ANCHO_VENTANA = 400
ALTO_VENTANA = 600


def obtener_url_guardada():
    """Carga el último enlace usado o devuelve DeepSeek por defecto."""
    if os.path.exists(ARCHIVO_CONFIG):
        try:
            with open(ARCHIVO_CONFIG, "r", encoding="utf-8") as f:
                return json.load(f).get("url", URL_POR_DEFECTO)
        except Exception:
            pass
    return URL_POR_DEFECTO


def guardar_url(url):
    """Guarda el enlace para la próxima vez que abras el programa."""
    try:
        with open(ARCHIVO_CONFIG, "w", encoding="utf-8") as f:
            json.dump({"url": url}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def pedir_enlace():
    """Pide uno o varios enlaces para abrir múltiples ventanas flotantes."""
    enlaces = []
    url_actual = obtener_url_guardada()

    while True:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)

        if not enlaces:
            titulo = "Ventana 1 - Enlace inicial"
            mensaje = "Pega un enlace (DeepSeek, YouTube, Notion...):"
            valor_inicial = url_actual
        else:
            titulo = f"Ventana {len(enlaces) + 1} - Añadir otra"
            mensaje = f"Tienes {len(enlaces)} lista(s). Pega otro enlace o pulsa Cancelar para abrirlas:"
            valor_inicial = ""

        enlace = simpledialog.askstring(
            titulo,
            mensaje,
            initialvalue=valor_inicial,
            parent=root,
        )
        root.destroy()

        if enlace is None or not enlace.strip():
            # Si ya hay al menos un enlace, dejamos de pedir y pasamos a abrirlas
            if enlaces:
                break
            sys.exit(0)

        enlace = enlace.strip()
        if not enlace.startswith(("http://", "https://")):
            enlace = "https://" + enlace

        enlaces.append(enlace)
        guardar_url(enlace)

    return enlaces


if __name__ == "__main__":
    # 1. Pedimos uno o más enlaces
    urls_destino = pedir_enlace()

    # 2. Creamos una ventana flotante por cada enlace ingresado, ligeramente escalonadas
    for i, url in enumerate(urls_destino):
        desplazamiento = i * 35
        webview.create_window(
            title=f"Ventana Flotante {i + 1}",
            url=url,
            width=ANCHO_VENTANA,
            height=ALTO_VENTANA,
            x=100 + desplazamiento,
            y=100 + desplazamiento,
            on_top=True,      # Siempre flotando encima de tus otras ventanas
            resizable=True,   # Puedes estirarla o encogerla libremente
        )

    # private_mode=False mantiene tus sesiones iniciadas (cookies) en todas las ventanas
    webview.start(private_mode=False)