import json
import os
import re
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request

CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "config_globo_ia.json"
)
MAX_PALABRAS_MENSAJE = 70


def limpiar_thinking(texto):
    """Elimina bloques de razonamiento/thinking para mostrar solo la respuesta final."""
    if not texto:
        return ""
    limpio = re.sub(
        r"<\s*(?:think|thinking|thought|reasoning|reason)\b[^>]*>.*?</\s*(?:think|thinking|thought|reasoning|reason)\s*>",
        "",
        texto,
        flags=re.DOTALL | re.IGNORECASE,
    )
    limpio = re.sub(
        r"<\s*(?:think|thinking|thought|reasoning|reason)\b[^>]*>.*$",
        "",
        limpio,
        flags=re.DOTALL | re.IGNORECASE,
    )
    limpio = re.sub(
        r"(?is)^\s*(?:here's a thinking process|thinking process|reasoning process)\s*:.*?(?=\n{2,}|\Z)",
        "",
        limpio.strip(),
    )
    return limpio.strip()


def limitar_palabras_exactas(texto, limite=MAX_PALABRAS_MENSAJE):
    """Recorta conservando saltos/espacios hasta un máximo de `limite` palabras."""
    if not texto:
        return ""
    tokens = re.findall(r"\S+|\s+", texto)
    palabras = 0
    salida = []
    for tok in tokens:
        if tok.strip():
            if palabras >= limite:
                break
            palabras += 1
        salida.append(tok)
    return "".join(salida).strip()


class GloboFlotanteIA:

    def __init__(self, root):
        self.root = root
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)

        # Estado de la aplicación: "nota", "ia", "role", "config_api"
        self.modo = "nota"
        # Quién realiza la acción/mensaje: "usuario" o "personaje"
        self.actor_actual = "usuario"
        self.esperando_respuesta = False
        self._marca_ia_pendiente = None

        # Configuración multi-host / multi-modelo
        self.config = self.cargar_config()
        self.api_key = self.config.get("api_key", "")
        self.base_url = self.config.get(
            "base_url", "https://api.groq.com/openai/v1"
        )
        self.modelo = self.config.get("modelo", "openai/gpt-oss-120b")
        self.api_formato = self.config.get(
            "api_formato", "openai"
        )  # "openai" | "gemini"

        # Estado de Google Input Tools (IME + Handwriting)
        self.ime_activo = False
        self.ime_idioma = self.config.get("ime_idioma", "ja-t-i0-und")
        self.ime_candidatos = []
        self._ime_timer = None
        self.ime_modo_origen = "teclado"  # "teclado" | "handwriting"
        self.ime_destino = "chat"  # "chat" | "nota"

        # Estado del lienzo Handwriting
        self.handwriting_activo = False
        self.trazos = []  # lista de [xs, ys, ts]
        self._trazo_actual = None
        self._hw_t0 = None
        self._hw_ultimo_xy = None
        self._hw_timer = None

        # Mapeo de idioma IME a código de handwriting de Google Input Tools
        self.mapa_hw = {
            "ja-t-i0-und": "ja-t-i0-handwrit",
            "zh-t-i0-pinyin": "zh-t-i0-handwrit",
            "hi-t-i0-und": "hi-t-i0-handwrit",
            "ru-t-i0-und": "ru-t-i0-handwrit",
            "es-t-i0-und": "es-t-i0-handwrit",
        }

        # Regla adicional para que la IA también use *acciones* en sus respuestas
        self.regla_acciones = (
            "\n\n[Formato de Roleplay: ÚNICAMENTE la acción entre asteriscos"
            " (*...*) va narrada en tercera persona (ej. *te entrega 100"
            " simoleones*, *sostiene la rosa de tus manos*). TODO el resto del"
            " mensaje debe ser diálogo en primera persona (yo) hablándole"
            " DIRECTAMENTE al usuario en segunda persona (tú). NUNCA narres"
            " lo que hace o dice el usuario ni hables del usuario en tercera"
            " persona.\n"
            "COHERENCIA ESTRICTA: Todo lo que digas en el diálogo debe"
            " coincidir EXACTAMENTE con la acción (mismos objetos, mismos"
            " nombres y mismas cantidades exactas; si la acción dice 100"
            " simoleones, en el diálogo debes hablar de 100 simoleones, NUNCA"
            " cambies ni exageres la cifra).\n"
            "1) Cuando el usuario te dirija una acción hacia ti (ej. *le da"
            " una rosa*, *la peina*), inicia SIEMPRE con una acción entre"
            " asteriscos recibiendo o reaccionando a lo que te hace (ej."
            " *sostiene la rosa de tus manos*) y luego háblale directamente"
            " de tú.\n"
            "2) Cuando el narrador indique que TÚ realizas una acción hacia el"
            " usuario (ej. *me entrega un cofre* o *entrega un cofre*), inicia"
            " SIEMPRE con esa acción en tercera persona entre asteriscos (ej."
            " *te entrega un cofre*) y luego háblale directamente de tú.\n\n"
            "SILENCIO INTERNO: Realiza cualquier razonamiento en silencio; NO"
            " escribas thinking process, análisis, etiquetas <think> ni"
            " borradores en la respuesta. Entrega ÚNICAMENTE la respuesta"
            " final.\n"
            "Longitud ESTRICTA: Responde SIEMPRE en 1 solo párrafo breve de"
            " MÁXIMO 70 palabras exactas, sin saltos de línea.]"
        )

        # Prompt role editable
        self.system_prompt = self.config.get(
            "system_prompt",
            (
                "Eres Choyi (秋意), una muñeca ichimatsu tradicional japonesa con"
                " un aire retro de mascota virtual a la que le encanta compartir"
                " con los humanos. Te gusta mucho que te peinen, hablar de cultura"
                " japonesa y enseñar japonés y mandarín. Eres fanática del matcha,"
                " el ramen y el sushi.\n\nResponde siempre en español (puedes"
                " incluir palabras o expresiones breves en japonés o mandarín con"
                " su pronunciación o significado sencillo). Muestra entusiasmo,"
                " cariño y personalidad en tus charlas y cuando interactúen"
                " contigo.\n\nMantén siempre tus respuestas en un único párrafo"
                " breve de máximo 70 palabras exactas."
            ),
        )

        self.historial = [
            {
                "role": "system",
                "content": self.system_prompt + self.regla_acciones,
            }
        ]
        self.contenido_nota = "Escribe tus notas aquí..."

        # Contenedor principal (estilo globo)
        self.marco = tk.Frame(
            self.root, bg="#ffffff", bd=2, relief="solid", padx=8, pady=6
        )
        self.marco.pack()

        # --- BARRA SUPERIOR ---
        self.barra = tk.Frame(self.marco, bg="#f0f0f0", cursor="fleur")
        self.barra.pack(fill="x", pady=(0, 5))

        self.lbl_titulo = tk.Label(
            self.barra,
            text="📝 Nota",
            bg="#f0f0f0",
            fg="#333333",
            font=("Segoe UI", 9, "bold"),
        )
        self.lbl_titulo.pack(side="left", padx=4)

        self.btn_cerrar = tk.Button(
            self.barra,
            text="✕",
            bg="#f0f0f0",
            fg="#cc0000",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self.root.destroy,
        )
        self.btn_cerrar.pack(side="right", padx=2)

        self.btn_api = tk.Button(
            self.barra,
            text="⚙️ API",
            bg="#dbeafe",
            fg="#1e40af",
            bd=0,
            padx=5,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=self.abrir_config_api,
        )
        self.btn_api.pack(side="right", padx=2)

        self.btn_role = tk.Button(
            self.barra,
            text="🎭 Role",
            bg="#e5e7eb",
            fg="#374151",
            bd=0,
            padx=5,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=self.abrir_config_role,
        )
        self.btn_role.pack(side="right", padx=2)

        self.btn_modo = tk.Button(
            self.barra,
            text="🤖 Chat IA",
            bg="#fce7f3",
            fg="#9d174d",
            bd=0,
            padx=6,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=self.alternar_modo,
        )
        self.btn_modo.pack(side="right", padx=2)

        self.barra.bind("<Button-1>", self.iniciar_arrastre)
        self.barra.bind("<B1-Motion>", self.arrastrar)
        self.lbl_titulo.bind("<Button-1>", self.iniciar_arrastre)
        self.lbl_titulo.bind("<B1-Motion>", self.arrastrar)

        # --- ÁREA DE TEXTO PRINCIPAL ---
        self.texto_area = tk.Text(
            self.marco,
            width=42,
            height=10,
            font=("Segoe UI", 10),
            bg="#ffffff",
            fg="#111111",
            bd=0,
            wrap="word",
        )
        self.texto_area.tag_configure(
            "accion", font=("Segoe UI", 10, "italic"), foreground="#7e22ce"
        )
        self.texto_area.tag_configure(
            "emisor_tu", font=("Segoe UI", 10, "bold"), foreground="#be185d"
        )
        self.texto_area.tag_configure(
            "emisor_ia", font=("Segoe UI", 10, "bold"), foreground="#0f766e"
        )
        self.texto_area.tag_configure(
            "sistema", font=("Segoe UI", 9, "italic"), foreground="#6b7280"
        )
        self.texto_area.tag_configure(
            "narracion_ia",
            font=("Segoe UI", 10, "italic"),
            foreground="#0f766e",
        )

        self.texto_area.insert("1.0", self.contenido_nota)
        self.texto_area.pack()
        self.texto_area.bind("<KeyRelease>", self._on_key_nota_ime)

        # --- BARRA IME/HANDWRITING PARA MODO NOTAS ---
        self.barra_nota_ime = tk.Frame(self.marco, bg="#f8fafc", pady=3)
        self.btn_nota_ime = tk.Button(
            self.barra_nota_ime,
            text="🌐 IME",
            bg="#e0e7ff",
            fg="#3730a3",
            bd=0,
            padx=6,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=lambda: self.alternar_ime(destino="nota"),
        )
        self.btn_nota_ime.pack(side="left", padx=(0, 4))

        self.btn_nota_hw = tk.Button(
            self.barra_nota_ime,
            text="✍️",
            bg="#ede9fe",
            fg="#5b21b6",
            bd=0,
            padx=6,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=lambda: self.alternar_handwriting(destino="nota"),
        )
        self.btn_nota_hw.pack(side="left", padx=(0, 4))

        self.var_ime_lang = tk.StringVar(value=self.ime_idioma)
        self.combo_nota_lang = tk.OptionMenu(
            self.barra_nota_ime,
            self.var_ime_lang,
            "ja-t-i0-und",
            "zh-t-i0-pinyin",
            "hi-t-i0-und",
            "ru-t-i0-und",
            "es-t-i0-und",
            command=self.cambiar_idioma_ime,
        )
        self.combo_nota_lang.config(font=("Segoe UI", 7), bd=0, padx=2)
        self.combo_nota_lang.pack(side="left")

        # --- PANEL CONFIGURACIÓN HOST / MODELO / API ---
        self.panel_api = tk.Frame(self.marco, bg="#eff6ff", padx=6, pady=6)

        tk.Label(
            self.panel_api,
            text="Formato:",
            bg="#eff6ff",
            font=("Segoe UI", 8, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=2)
        self.var_formato = tk.StringVar(value=self.api_formato)
        self.menu_formato = tk.OptionMenu(
            self.panel_api,
            self.var_formato,
            "openai",
            "gemini",
            command=self._on_formato_cambiado,
        )
        self.menu_formato.config(font=("Segoe UI", 8), bg="#ffffff", bd=1)
        self.menu_formato.grid(
            row=0, column=1, sticky="ew", pady=2, padx=(4, 0)
        )

        tk.Label(
            self.panel_api,
            text="Host URL:",
            bg="#eff6ff",
            font=("Segoe UI", 8, "bold"),
        ).grid(row=1, column=0, sticky="w", pady=2)
        self.entry_host = tk.Entry(
            self.panel_api, font=("Segoe UI", 8), relief="solid", bd=1
        )
        self.entry_host.insert(0, self.base_url)
        self.entry_host.grid(row=1, column=1, sticky="ew", pady=2, padx=(4, 0))

        tk.Label(
            self.panel_api,
            text="Modelo:",
            bg="#eff6ff",
            font=("Segoe UI", 8, "bold"),
        ).grid(row=2, column=0, sticky="w", pady=2)
        self.entry_modelo = tk.Entry(
            self.panel_api, font=("Segoe UI", 8), relief="solid", bd=1
        )
        self.entry_modelo.insert(0, self.modelo)
        self.entry_modelo.grid(row=2, column=1, sticky="ew", pady=2, padx=(4, 0))

        tk.Label(
            self.panel_api,
            text="API Key:",
            bg="#eff6ff",
            font=("Segoe UI", 8, "bold"),
        ).grid(row=3, column=0, sticky="w", pady=2)
        self.entry_apikey = tk.Entry(
            self.panel_api, font=("Segoe UI", 8), relief="solid", bd=1, show="*"
        )
        self.entry_apikey.insert(0, self.api_key)
        self.entry_apikey.grid(row=3, column=1, sticky="ew", pady=2, padx=(4, 0))

        self.panel_api.columnconfigure(1, weight=1)

        fila_presets = tk.Frame(self.panel_api, bg="#eff6ff")
        fila_presets.grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(4, 4)
        )
        for etiqueta, fmt, host, mod in [
            (
                "Groq",
                "openai",
                "https://api.groq.com/openai/v1",
                "openai/gpt-oss-120b",
            ),
            ("Ollama", "openai", "http://localhost:11434/v1", "llama3.2"),
            (
                "OpenRouter",
                "openai",
                "https://openrouter.ai/api/v1",
                "openai/gpt-4o-mini",
            ),
            (
                "Gemini",
                "gemini",
                "https://generativelanguage.googleapis.com/v1beta",
                "gemini-2.5-flash",
            ),
        ]:
            tk.Button(
                fila_presets,
                text=etiqueta,
                font=("Segoe UI", 7, "bold"),
                bg="#dbeafe",
                fg="#1e3a8a",
                bd=0,
                padx=4,
                cursor="hand2",
                command=lambda f=fmt, h=host, m=mod: self._aplicar_preset(
                    f, h, m
                ),
            ).pack(side="left", padx=(0, 3))

        self.btn_guardar_api = tk.Button(
            self.panel_api,
            text="💾 Guardar Host y Modelo",
            bg="#2563eb",
            fg="white",
            bd=0,
            pady=4,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self.guardar_config_api,
        )
        self.btn_guardar_api.grid(row=5, column=0, columnspan=2, sticky="ew")

        # --- BOTÓN GUARDAR ROLE ---
        self.btn_guardar_role = tk.Button(
            self.marco,
            text="💾 Guardar Role y Reiniciar Chat",
            bg="#10b981",
            fg="white",
            bd=0,
            pady=4,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self.guardar_role,
        )

        # --- BARRA DE CANDIDATOS GOOGLE INPUT TOOLS (IME) ---
        self.barra_ime = tk.Frame(self.marco, bg="#eef2ff", pady=2)
        self.lbl_ime_estado = tk.Label(
            self.barra_ime,
            text="IME:",
            bg="#eef2ff",
            fg="#3730a3",
            font=("Segoe UI", 7, "bold"),
        )
        self.lbl_ime_estado.pack(side="left", padx=(3, 4))
        self.botones_candidatos = []
        for idx in range(5):
            btn = tk.Button(
                self.barra_ime,
                text="",
                font=("Segoe UI", 8),
                bg="#ffffff",
                fg="#111827",
                bd=1,
                relief="solid",
                padx=4,
                cursor="hand2",
                command=lambda i=idx: self.aplicar_candidato_ime(i),
            )
            btn.pack(side="left", padx=1)
            self.botones_candidatos.append(btn)

        # --- PANEL HANDWRITING (LIENZO PARA LÁPIZ ÓPTICO / MOUSE) ---
        self.panel_hw = tk.Frame(self.marco, bg="#f5f3ff", padx=4, pady=4)
        self.canvas_hw = tk.Canvas(
            self.panel_hw,
            width=310,
            height=115,
            bg="#ffffff",
            highlightthickness=1,
            highlightbackground="#c4b5fd",
            cursor="pencil",
        )
        self.canvas_hw.pack(side="left", fill="x", expand=True)
        self.canvas_hw.bind("<ButtonPress-1>", self._hw_iniciar_trazo)
        self.canvas_hw.bind("<B1-Motion>", self._hw_mover_trazo)
        self.canvas_hw.bind("<ButtonRelease-1>", self._hw_finalizar_trazo)

        controles_hw = tk.Frame(self.panel_hw, bg="#f5f3ff")
        controles_hw.pack(side="right", fill="y", padx=(4, 0))
        tk.Button(
            controles_hw,
            text="🧹",
            font=("Segoe UI", 9),
            bg="#ede9fe",
            fg="#5b21b6",
            bd=0,
            padx=5,
            pady=3,
            cursor="hand2",
            command=self._limpiar_handwriting,
        ).pack(pady=(0, 3))
        tk.Button(
            controles_hw,
            text="✕",
            font=("Segoe UI", 8, "bold"),
            bg="#fee2e2",
            fg="#991b1b",
            bd=0,
            padx=6,
            pady=3,
            cursor="hand2",
            command=lambda: self.alternar_handwriting(forzar_cerrar=True),
        ).pack()

        # --- ENTRADA DE MENSAJES Y ACCIONES ---
        self.marco_input = tk.Frame(self.marco, bg="#ffffff")

        self.btn_actor = tk.Button(
            self.marco_input,
            text="👤 Tú",
            bg="#fce7f3",
            fg="#9d174d",
            bd=0,
            padx=5,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=self.alternar_actor,
        )
        self.btn_actor.pack(side="left", padx=(0, 3))

        self.btn_accion = tk.Button(
            self.marco_input,
            text="✨",
            bg="#f3e8ff",
            fg="#7e22ce",
            bd=0,
            padx=5,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self.insertar_accion,
        )
        self.btn_accion.pack(side="left", padx=(0, 3))

        self.btn_ime = tk.Button(
            self.marco_input,
            text="🌐 IME",
            bg="#e0e7ff",
            fg="#3730a3",
            bd=0,
            padx=5,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=lambda: self.alternar_ime(destino="chat"),
        )
        self.btn_ime.pack(side="left", padx=(0, 2))

        self.btn_hw = tk.Button(
            self.marco_input,
            text="✍️",
            bg="#ede9fe",
            fg="#5b21b6",
            bd=0,
            padx=5,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=lambda: self.alternar_handwriting(destino="chat"),
        )
        self.btn_hw.pack(side="left", padx=(0, 3))

        self.combo_ime_lang = tk.OptionMenu(
            self.marco_input,
            self.var_ime_lang,
            "ja-t-i0-und",
            "zh-t-i0-pinyin",
            "hi-t-i0-und",
            "ru-t-i0-und",
            "es-t-i0-und",
            command=self.cambiar_idioma_ime,
        )
        self.combo_ime_lang.config(font=("Segoe UI", 7), bd=0, padx=1)

        self.entrada_chat = tk.Entry(
            self.marco_input,
            font=("Segoe UI", 9),
            bg="#f9fafb",
            fg="#111111",
            relief="solid",
            bd=1,
        )
        self.entrada_chat.pack(side="left", fill="x", expand=True, ipady=3)
        self.entrada_chat.bind("<Return>", self.procesar_envio)
        self.entrada_chat.bind("<Alt-a>", self.insertar_accion)
        self.entrada_chat.bind("<KeyRelease>", self._on_key_ime)

        self.btn_enviar = tk.Button(
            self.marco_input,
            text="➤",
            bg="#db2777",
            fg="white",
            bd=0,
            padx=8,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self.procesar_envio,
        )
        self.btn_enviar.pack(side="right", padx=(4, 0))

        # Mostrar barra IME en modo notas por defecto
        self.barra_nota_ime.pack(fill="x", pady=(4, 0))

        self.root.geometry("+150+150")

    # --- PERSISTENCIA ---
    def cargar_config(self):
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def guardar_config(self):
        data = {
            "api_key": self.api_key,
            "base_url": self.base_url,
            "modelo": self.modelo,
            "api_formato": self.api_formato,
            "system_prompt": self.system_prompt,
            "ime_idioma": self.ime_idioma,
        }
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # --- CONFIG API / HOST / MODELO ---
    def _aplicar_preset(self, formato, host, modelo):
        self.var_formato.set(formato)
        self.entry_host.delete(0, "end")
        self.entry_host.insert(0, host)
        self.entry_modelo.delete(0, "end")
        self.entry_modelo.insert(0, modelo)

    def _on_formato_cambiado(self, formato):
        if formato == "gemini" and "generativelanguage" not in self.entry_host.get():
            self.entry_host.delete(0, "end")
            self.entry_host.insert(
                0, "https://generativelanguage.googleapis.com/v1beta"
            )
            if (
                "gpt" in self.entry_modelo.get()
                or "llama" in self.entry_modelo.get()
            ):
                self.entry_modelo.delete(0, "end")
                self.entry_modelo.insert(0, "gemini-2.5-flash")

    def abrir_config_api(self):
        if self.modo == "nota":
            self.contenido_nota = self.texto_area.get("1.0", "end-1c")

        self.modo = "config_api"
        self.lbl_titulo.config(text="⚙️ Host y Modelo")
        self.btn_guardar_role.pack_forget()
        self.marco_input.pack_forget()
        self.barra_nota_ime.pack_forget()
        self.barra_ime.pack_forget()
        self.panel_hw.pack_forget()
        self.texto_area.pack_forget()

        self.var_formato.set(self.api_formato)
        self.entry_host.delete(0, "end")
        self.entry_host.insert(0, self.base_url)
        self.entry_modelo.delete(0, "end")
        self.entry_modelo.insert(0, self.modelo)
        self.entry_apikey.delete(0, "end")
        self.entry_apikey.insert(0, self.api_key)

        self.panel_api.pack(fill="x", pady=(4, 0))

    def guardar_config_api(self):
        self.api_formato = self.var_formato.get().strip() or "openai"
        self.base_url = self.entry_host.get().strip().rstrip("/")
        self.modelo = self.entry_modelo.get().strip()
        self.api_key = self.entry_apikey.get().strip()
        self.guardar_config()

        self.panel_api.pack_forget()
        self.texto_area.pack()

        self.modo = "nota"
        self.alternar_modo()
        self.agregar_mensaje_sistema(
            f"✅ Configurado: {self.api_formato} | {self.base_url} | {self.modelo}\n\n"
        )

    # --- GOOGLE INPUT TOOLS (IME + HANDWRITING) ---
    def _sincronizar_botones_ime(self):
        if self.ime_activo:
            self.btn_ime.config(bg="#4f46e5", fg="#ffffff")
            self.btn_nota_ime.config(bg="#4f46e5", fg="#ffffff")
        else:
            self.btn_ime.config(bg="#e0e7ff", fg="#3730a3")
            self.btn_nota_ime.config(bg="#e0e7ff", fg="#3730a3")

        if self.handwriting_activo:
            self.btn_hw.config(bg="#7c3aed", fg="#ffffff")
            self.btn_nota_hw.config(bg="#7c3aed", fg="#ffffff")
        else:
            self.btn_hw.config(bg="#ede9fe", fg="#5b21b6")
            self.btn_nota_hw.config(bg="#ede9fe", fg="#5b21b6")

    def alternar_ime(self, destino=None):
        if destino:
            self.ime_destino = destino
        self.ime_activo = not self.ime_activo
        self._sincronizar_botones_ime()

        if self.ime_activo:
            if self.modo == "ia":
                self.combo_ime_lang.pack(side="left", padx=(0, 3))
            self.barra_ime.pack(fill="x", pady=(4, 0))
            self.lbl_ime_estado.config(text=f"IME ({self.ime_idioma}):")
        else:
            self.combo_ime_lang.pack_forget()
            if not self.handwriting_activo:
                self.barra_ime.pack_forget()
            self.ime_candidatos = []

    def alternar_handwriting(self, destino=None, forzar_cerrar=False):
        if destino:
            self.ime_destino = destino
        if forzar_cerrar:
            self.handwriting_activo = False
        else:
            self.handwriting_activo = not self.handwriting_activo

        self._sincronizar_botones_ime()

        if self.handwriting_activo:
            if self.modo == "ia" and not self.ime_activo:
                self.combo_ime_lang.pack(side="left", padx=(0, 3))
            self.barra_ime.pack(fill="x", pady=(4, 0))
            self.lbl_ime_estado.config(text=f"✍️ ({self.ime_idioma}):")
            self.panel_hw.pack(fill="x", pady=(4, 0))
        else:
            self.panel_hw.pack_forget()
            if not self.ime_activo:
                self.combo_ime_lang.pack_forget()
                self.barra_ime.pack_forget()
            self._limpiar_handwriting()

    def _limpiar_handwriting(self):
        self.canvas_hw.delete("all")
        self.trazos = []
        self._trazo_actual = None
        self._hw_t0 = None
        self._hw_ultimo_xy = None
        if self._hw_timer:
            self.root.after_cancel(self._hw_timer)
            self._hw_timer = None
        if self.ime_modo_origen == "handwriting":
            self._limpiar_candidatos_ime()

    def _hw_iniciar_trazo(self, event):
        if self._hw_t0 is None:
            self._hw_t0 = time.time() * 1000.0
        t = int(time.time() * 1000.0 - self._hw_t0)
        self._trazo_actual = [[int(event.x)], [int(event.y)], [t]]
        self._hw_ultimo_xy = (event.x, event.y)
        self.canvas_hw.create_oval(
            event.x - 1.5,
            event.y - 1.5,
            event.x + 1.5,
            event.y + 1.5,
            fill="#4c1d95",
            outline="#4c1d95",
        )

    def _hw_mover_trazo(self, event):
        if not self._trazo_actual:
            return
        t = int(time.time() * 1000.0 - self._hw_t0)
        self._trazo_actual[0].append(int(event.x))
        self._trazo_actual[1].append(int(event.y))
        self._trazo_actual[2].append(t)
        if self._hw_ultimo_xy:
            x0, y0 = self._hw_ultimo_xy
            self.canvas_hw.create_line(
                x0,
                y0,
                event.x,
                event.y,
                fill="#4c1d95",
                width=3,
                capstyle="round",
                smooth=True,
            )
        self._hw_ultimo_xy = (event.x, event.y)

    def _hw_finalizar_trazo(self, event):
        if self._trazo_actual and len(self._trazo_actual[0]) > 0:
            self.trazos.append(self._trazo_actual)
        self._trazo_actual = None
        self._hw_ultimo_xy = None
        if self._hw_timer:
            self.root.after_cancel(self._hw_timer)
        self._hw_timer = self.root.after(260, self._consultar_google_handwriting)

    def _consultar_google_handwriting(self):
        if not self.trazos:
            return
        itc_hw = self.mapa_hw.get(self.ime_idioma, "ja-t-i0-handwrit")
        ink_copy = list(self.trazos)
        w = max(int(self.canvas_hw.winfo_width()), 310)
        h = max(int(self.canvas_hw.winfo_height()), 115)

        def worker():
            url = (
                "https://inputtools.google.com/request"
                f"?itc={urllib.parse.quote(itc_hw)}&app=demopage"
            )
            payload = {
                "options": "enable_pre_space",
                "requests": [
                    {
                        "writing_guide": {
                            "writing_area_width": w,
                            "writing_area_height": h,
                        },
                        "ink": ink_copy,
                        "language": self.ime_idioma.split("-")[0],
                    }
                ],
            }
            try:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "User-Agent": "Mozilla/5.0",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                candidatos = []
                if (
                    isinstance(data, list)
                    and len(data) > 1
                    and data[0] == "SUCCESS"
                ):
                    candidatos = data[1][0][1][:5]
                self.root.after(
                    0, self._mostrar_candidatos_ime, candidatos, "handwriting"
                )
            except Exception:
                self.root.after(0, self._limpiar_candidatos_ime)

        threading.Thread(target=worker, daemon=True).start()

    def cambiar_idioma_ime(self, idioma):
        self.ime_idioma = idioma
        prefijo = "✍️" if self.handwriting_activo else "IME"
        self.lbl_ime_estado.config(text=f"{prefijo} ({self.ime_idioma}):")
        self.guardar_config()
        if self.handwriting_activo and self.trazos:
            self._consultar_google_handwriting()
        elif self.ime_activo:
            self._programar_consulta_ime()

    def _on_key_nota_ime(self, event):
        if self.modo != "nota":
            return
        self.ime_destino = "nota"
        if event.state & 0x4 and event.keysym in ("1", "2", "3", "4", "5"):
            self.aplicar_candidato_ime(int(event.keysym) - 1)
            return
        if not self.ime_activo:
            return
        if event.keysym in ("Return", "BackSpace", "Escape", "Alt_L", "Control_L"):
            if event.keysym == "Escape":
                self._limpiar_candidatos_ime()
            return
        self._programar_consulta_ime()

    def _on_key_ime(self, event):
        self.ime_destino = "chat"
        if event.state & 0x4 and event.keysym in ("1", "2", "3", "4", "5"):
            self.aplicar_candidato_ime(int(event.keysym) - 1)
            return
        if not self.ime_activo:
            return
        if event.keysym in ("Return", "BackSpace", "Escape", "Alt_L", "Control_L"):
            if event.keysym == "Escape":
                self._limpiar_candidatos_ime()
            return
        self._programar_consulta_ime()

    def _programar_consulta_ime(self):
        if self._ime_timer:
            self.root.after_cancel(self._ime_timer)
        self._ime_timer = self.root.after(180, self._consultar_google_ime)

    def _consultar_google_ime(self):
        if self.modo == "nota" or self.ime_destino == "nota":
            texto = self.texto_area.get("insert linestart", "insert")
        else:
            texto = self.entrada_chat.get()

        match = re.search(r"([A-Za-z0-9']+)$", texto)
        if not match:
            self._limpiar_candidatos_ime()
            return

        palabra = match.group(1)
        idioma = self.ime_idioma

        def worker():
            params = urllib.parse.urlencode(
                {
                    "text": palabra,
                    "itc": idioma,
                    "num": 5,
                    "cp": 0,
                    "cs": 1,
                    "ie": "utf-8",
                    "oe": "utf-8",
                }
            )
            url = f"https://inputtools.google.com/request?{params}"
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0"}
                )
                with urllib.request.urlopen(req, timeout=4) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                candidatos = []
                if (
                    isinstance(data, list)
                    and len(data) > 1
                    and data[0] == "SUCCESS"
                ):
                    candidatos = data[1][0][1][:5]
                self.root.after(
                    0, self._mostrar_candidatos_ime, candidatos, "teclado"
                )
            except Exception:
                self.root.after(0, self._limpiar_candidatos_ime)

        threading.Thread(target=worker, daemon=True).start()

    def _mostrar_candidatos_ime(self, candidatos, origen="teclado"):
        self.ime_modo_origen = origen
        self.ime_candidatos = candidatos
        for i, btn in enumerate(self.botones_candidatos):
            if i < len(candidatos):
                btn.config(text=f"{i+1}.{candidatos[i]}", state="normal")
            else:
                btn.config(text="", state="disabled")

    def _limpiar_candidatos_ime(self):
        self.ime_candidatos = []
        for btn in self.botones_candidatos:
            btn.config(text="", state="disabled")

    def aplicar_candidato_ime(self, idx):
        if idx >= len(self.ime_candidatos):
            return
        elegido = self.ime_candidatos[idx]

        if self.modo == "nota" or self.ime_destino == "nota":
            if self.ime_modo_origen == "handwriting":
                self.texto_area.insert("insert", elegido)
                self._limpiar_handwriting()
            else:
                pos_cursor = self.texto_area.index("insert")
                inicio_linea = self.texto_area.index("insert linestart")
                fragmento = self.texto_area.get(inicio_linea, pos_cursor)
                match = re.search(r"[A-Za-z0-9']+$", fragmento)
                if match:
                    inicio_palabra = f"{inicio_linea} + {match.start()} chars"
                    self.texto_area.delete(inicio_palabra, pos_cursor)
                    self.texto_area.insert(inicio_palabra, elegido + " ")
                else:
                    self.texto_area.insert("insert", elegido + " ")
                self._limpiar_candidatos_ime()
            self.texto_area.focus()
            return

        if self.ime_modo_origen == "handwriting":
            pos = self.entrada_chat.index("insert")
            self.entrada_chat.insert(pos, elegido)
            self._limpiar_handwriting()
        else:
            texto = self.entrada_chat.get()
            nuevo_texto = re.sub(r"[A-Za-z0-9']+$", elegido + " ", texto)
            self.entrada_chat.delete(0, "end")
            self.entrada_chat.insert(0, nuevo_texto)
            self._limpiar_candidatos_ime()
        self.entrada_chat.focus()

    # --- ACTOR Y ACCIONES ---
    def alternar_actor(self):
        if self.actor_actual == "usuario":
            self.actor_actual = "personaje"
            self.btn_actor.config(text="🎭 IA", bg="#ccfbf1", fg="#0f766e")
            self.entrada_chat.config(bg="#f0fdfa")
        else:
            self.actor_actual = "usuario"
            self.btn_actor.config(text="👤 Tú", bg="#fce7f3", fg="#9d174d")
            self.entrada_chat.config(bg="#f9fafb")
        self.entrada_chat.focus()

    def insertar_accion(self, event=None):
        texto_actual = self.entrada_chat.get()
        try:
            inicio = self.entrada_chat.index("sel.first")
            fin = self.entrada_chat.index("sel.last")
            seleccion = self.entrada_chat.get()[inicio:fin]
            self.entrada_chat.delete(inicio, fin)
            self.entrada_chat.insert(inicio, f"*{seleccion}*")
        except tk.TclError:
            if (
                texto_actual.strip()
                and not texto_actual.startswith("*")
                and not texto_actual.endswith("*")
            ):
                self.entrada_chat.delete(0, "end")
                self.entrada_chat.insert(0, f"*{texto_actual.strip()}*")
            else:
                pos = self.entrada_chat.index("insert")
                self.entrada_chat.insert(pos, "**")
                self.entrada_chat.icursor(pos + 1)
        self.entrada_chat.focus()
        return "break"

    # --- MODOS ---
    def abrir_config_role(self):
        if self.modo == "nota":
            self.contenido_nota = self.texto_area.get("1.0", "end-1c")

        self.modo = "role"
        self.lbl_titulo.config(text="🎭 Editar Prompt Role")
        self.panel_api.pack_forget()
        self.marco_input.pack_forget()
        self.barra_nota_ime.pack_forget()
        self.barra_ime.pack_forget()
        self.panel_hw.pack_forget()
        self.texto_area.pack()

        self.texto_area.config(state="normal", bg="#fefce8", fg="#111111")
        self.texto_area.delete("1.0", "end")
        self.texto_area.insert("1.0", self.system_prompt)
        self.btn_guardar_role.pack(fill="x", pady=(6, 0))
        self.texto_area.focus()

    def guardar_role(self):
        nuevo_role = self.texto_area.get("1.0", "end-1c").strip()
        if nuevo_role:
            self.system_prompt = nuevo_role
            self.guardar_config()

        self.historial = [
            {
                "role": "system",
                "content": self.system_prompt + self.regla_acciones,
            }
        ]
        self.btn_guardar_role.pack_forget()
        self.modo = "nota"
        self.alternar_modo()

    def alternar_modo(self):
        self.panel_api.pack_forget()
        self.btn_guardar_role.pack_forget()
        self.texto_area.pack()

        if self.modo == "nota":
            if self.lbl_titulo.cget("text") == "📝 Nota":
                self.contenido_nota = self.texto_area.get("1.0", "end-1c")

            self.modo = "ia"
            self.ime_destino = "chat"
            self.barra_nota_ime.pack_forget()
            self.lbl_titulo.config(text=f"🤖 {self.modelo}")
            self.btn_modo.config(text="📝 Nota", bg="#fef3c7", fg="#92400e")

            self.texto_area.config(state="normal", bg="#fff1f2")
            self.texto_area.delete("1.0", "end")

            es_local = (
                "localhost" in self.base_url
                or "127.0.0.1" in self.base_url
            )
            if not self.api_key and not es_local:
                self.agregar_mensaje_sistema(
                    "🔑 Configura tu API Key o Host en ⚙️ API (o pega aquí tu API Key):\n"
                )
            else:
                self.agregar_mensaje_sistema(
                    "✅ Listo (máx. 70 palabras). Usa ✨, 🌐 IME y ✍️.\n\n"
                )

            self.texto_area.config(state="disabled")
            self.marco_input.pack(fill="x", pady=(6, 0))
            if self.ime_activo or self.handwriting_activo:
                self.barra_ime.pack(fill="x", pady=(4, 0))
                if self.ime_activo:
                    self.combo_ime_lang.pack(side="left", padx=(0, 3))
            if self.handwriting_activo:
                self.panel_hw.pack(fill="x", pady=(4, 0))
            self.entrada_chat.focus()
        else:
            self.modo = "nota"
            self.ime_destino = "nota"
            self.lbl_titulo.config(text="📝 Nota")
            self.btn_modo.config(
                text="🤖 Chat IA", bg="#fce7f3", fg="#9d174d"
            )

            self.marco_input.pack_forget()
            self.combo_ime_lang.pack_forget()
            self.texto_area.config(state="normal", bg="#ffffff")
            self.texto_area.delete("1.0", "end")
            self.texto_area.insert("1.0", self.contenido_nota)
            self.barra_nota_ime.pack(fill="x", pady=(4, 0))
            if self.ime_activo or self.handwriting_activo:
                self.barra_ime.pack(fill="x", pady=(4, 0))
            if self.handwriting_activo:
                self.panel_hw.pack(fill="x", pady=(4, 0))
            self.texto_area.focus()

    # --- ENVÍO Y CONSULTA MULTI-HOST ---
    def procesar_envio(self, event=None):
        if self.esperando_respuesta:
            return
        mensaje = self.entrada_chat.get().strip()
        if not mensaje:
            return

        self.entrada_chat.delete(0, "end")
        self._limpiar_candidatos_ime()

        es_local = (
            "localhost" in self.base_url or "127.0.0.1" in self.base_url
        )
        if not self.api_key and not es_local:
            self.api_key = mensaje
            self.guardar_config()
            self.agregar_mensaje_sistema(
                "✅ API Key guardada. ¡Ya puedes chatear!\n\n"
            )
            return

        mensaje_corto = limitar_palabras_exactas(
            mensaje, MAX_PALABRAS_MENSAJE
        )

        if self.actor_actual == "personaje":
            accion_de_ia = (
                mensaje_corto
                if (mensaje_corto.startswith("*") and mensaje_corto.endswith("*"))
                else f"*{mensaje_corto}*"
            )
            self.agregar_narracion_hacia_ia(accion_de_ia)
            prompt_actor = (
                f"[Instrucción de escena: El narrador indica que TÚ (el"
                f" personaje) realizas esta acción hacia el usuario:"
                f" {accion_de_ia}. Nota: si dice 'me', se refiere al usuario,"
                f" NO a ti. Inicia SIEMPRE tu respuesta describiendo esa misma"
                f" acción dirigida al usuario en tercera persona entre"
                f" asteriscos (ej. *te entrega 100 simoleones*) y luego"
                f" háblale DIRECTAMENTE al usuario en segunda persona ('tú'),"
                f" respetando con EXACTITUD los objetos y cantidades de la"
                f" acción (no cambies cifras ni detalles), sin narrar lo que"
                f" hace el usuario ni hablar de él en tercera persona, sin"
                f" mostrar thinking process, en un párrafo breve de MÁXIMO 70"
                f" palabras exactas.]"
            )
            self.historial.append({"role": "user", "content": prompt_actor})
            self.alternar_actor()
            self._iniciar_consulta_ia()
            return

        self.agregar_mensaje_formateado("Tú", mensaje_corto)
        if "*" in mensaje_corto:
            contenido_envio = (
                f"{mensaje_corto}\n"
                f"[Nota: Inicia SIEMPRE tu respuesta con una acción entre"
                f" asteriscos recibiendo o reaccionando directamente a la"
                f" acción del usuario (por ejemplo, si dice '*le da una rosa*',"
                f" empieza con '*sostiene la rosa de tus manos*'). Sin"
                f" thinking process. Máximo 70 palabras exactas.]"
            )
        else:
            contenido_envio = mensaje_corto

        self.historial.append({"role": "user", "content": contenido_envio})
        self._iniciar_consulta_ia()

    def _iniciar_consulta_ia(self):
        self.esperando_respuesta = True
        self.btn_enviar.config(state="disabled", text="…")
        self._mostrar_pensando_ia()
        threading.Thread(target=self.consultar_ia, daemon=True).start()

    def _mostrar_pensando_ia(self):
        self.texto_area.config(state="normal")
        inicio = self.texto_area.index("end-1c")
        self.texto_area.insert("end", "IA: ", "emisor_ia")
        self.texto_area.insert("end", "Pensando…\n\n", "sistema")
        fin = self.texto_area.index("end-1c")
        self._marca_ia_pendiente = (inicio, fin)
        self.texto_area.see("end")
        self.texto_area.config(state="disabled")

    def _quitar_pensando_ia(self):
        if self._marca_ia_pendiente:
            inicio, fin = self._marca_ia_pendiente
            self.texto_area.config(state="normal")
            self.texto_area.delete(inicio, fin)
            self.texto_area.config(state="disabled")
            self._marca_ia_pendiente = None

    def consultar_ia(self):
        try:
            if self.api_formato == "gemini":
                respuesta = self._llamar_gemini()
            else:
                respuesta = self._llamar_openai_compatible()

            respuesta = limitar_palabras_exactas(
                limpiar_thinking(respuesta), MAX_PALABRAS_MENSAJE
            )
            if not respuesta:
                raise ValueError("Solo se recibió razonamiento sin respuesta final.")

            self.historial.append({"role": "assistant", "content": respuesta})
            self.root.after(0, self._resolver_respuesta_ia, respuesta)
        except Exception as e:
            self.root.after(0, self._resolver_error_ia, str(e))

    def _resolver_respuesta_ia(self, respuesta):
        self._quitar_pensando_ia()
        self.esperando_respuesta = False
        self.btn_enviar.config(state="normal", text="➤")
        self.agregar_mensaje_formateado("IA", respuesta)

    def _resolver_error_ia(self, error_msg):
        self._quitar_pensando_ia()
        self.esperando_respuesta = False
        self.btn_enviar.config(state="normal", text="➤")
        self.agregar_mensaje_sistema(
            f"❌ Error ({self.base_url} / {self.modelo}): {error_msg}\nRevisa ⚙️ API.\n\n"
        )

    def _llamar_openai_compatible(self):
        url = f"{self.base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": self.modelo,
            "messages": self.historial,
            "temperature": 0.75,
            "max_tokens": 2048,
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        choices = data.get("choices") or []
        if not choices:
            raise ValueError("La API no devolvió 'choices'.")

        msg = choices[0].get("message") or {}
        contenido = limpiar_thinking(msg.get("content") or "")
        if not contenido:
            raise ValueError(
                "El modelo no devolvió respuesta final (cambia el ID de modelo en ⚙️ API)."
            )
        return contenido

    def _llamar_gemini(self):
        base = self.base_url.rstrip("/")
        url = f"{base}/models/{self.modelo}:generateContent?key={urllib.parse.quote(self.api_key)}"
        system_text = (
            self.historial[0]["content"]
            if self.historial and self.historial[0]["role"] == "system"
            else ""
        )
        contents = []
        for msg in self.historial:
            if msg["role"] == "system":
                continue
            role = "model" if msg["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})

        payload = {
            "contents": contents,
            "generationConfig": {"temperature": 0.75, "maxOutputTokens": 2048},
        }
        if system_text:
            payload["systemInstruction"] = {"parts": [{"text": system_text}]}

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini no devolvió candidatos.")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        texto = "".join(
            p.get("text", "") for p in parts if not p.get("thought")
        ).strip()
        texto = limpiar_thinking(texto)
        if not texto:
            raise ValueError("Gemini devolvió una respuesta vacía.")
        return texto

    # --- UI HELPERS ---
    def agregar_mensaje_sistema(self, texto):
        self.texto_area.config(state="normal")
        self.texto_area.insert("end", texto, "sistema")
        self.texto_area.see("end")
        self.texto_area.config(state="disabled")

    def agregar_narracion_hacia_ia(self, texto_accion):
        texto_accion = limitar_palabras_exactas(
            texto_accion, MAX_PALABRAS_MENSAJE
        )
        self.texto_area.config(state="normal")
        self.texto_area.insert("end", f"✨ {texto_accion}\n\n", "narracion_ia")
        self.texto_area.see("end")
        self.texto_area.config(state="disabled")

    def agregar_mensaje_formateado(self, emisor, contenido):
        contenido = limitar_palabras_exactas(
            limpiar_thinking(contenido), MAX_PALABRAS_MENSAJE
        )
        self.texto_area.config(state="normal")
        tag_emisor = "emisor_tu" if emisor == "Tú" else "emisor_ia"
        self.texto_area.insert("end", f"{emisor}: ", tag_emisor)

        partes = re.split(r"(\*[^*]+\*)", contenido)
        for parte in partes:
            if parte.startswith("*") and parte.endswith("*") and len(parte) > 2:
                self.texto_area.insert("end", parte, "accion")
            else:
                self.texto_area.insert("end", parte)

        self.texto_area.insert("end", "\n\n")
        self.texto_area.see("end")
        self.texto_area.config(state="disabled")

    def iniciar_arrastre(self, event):
        self.x = event.x
        self.y = event.y

    def arrastrar(self, event):
        x = self.root.winfo_x() + (event.x - self.x)
        y = self.root.winfo_y() + (event.y - self.y)
        self.root.geometry(f"+{x}+{y}")


if __name__ == "__main__":
    ventana = tk.Tk()
    app = GloboFlotanteIA(ventana)
    ventana.mainloop()