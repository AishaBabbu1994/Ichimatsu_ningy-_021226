import re
import threading
import tkinter as tk
from groq import Groq


class GloboFlotanteIA:

    def __init__(self, root):
        self.root = root
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)

        # Estado de la aplicación: "nota", "ia", "config"
        self.modo = "nota"
        # Quién realiza la acción/mensaje: "usuario" o "personaje"
        self.actor_actual = "usuario"
        self.api_key = ""
        self.cliente_groq = None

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
            "Longitud: Responde siempre en 1 solo párrafo breve de unas"
            " 80 palabras aproximadamente, sin saltos de línea.]"
        )

        # Prompt role editable (por defecto viene con Choyi, pero puedes poner el que quieras)
        self.system_prompt = (
            "Eres Choyi (秋意), una muñeca ichimatsu tradicional japonesa con"
            " un aire retro de mascota virtual a la que le encanta compartir"
            " con los humanos. Te gusta mucho que te peinen, hablar de cultura"
            " japonesa y enseñar japonés y mandarín. Eres fanática del matcha,"
            " el ramen y el sushi.\n\nResponde siempre en español (puedes"
            " incluir palabras o expresiones breves en japonés o mandarín con"
            " su pronunciación o significado sencillo). Muestra entusiasmo,"
            " cariño y personalidad en tus charlas y cuando interactúen"
            " contigo.\n\nMantén siempre tus respuestas en un único párrafo"
            " breve de unas ochenta palabras."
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

        # --- BARRA SUPERIOR (Arrastrar, Cambiar Modo, Config Role y Cerrar) ---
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

        # Permitir arrastrar desde la barra superior
        self.barra.bind("<Button-1>", self.iniciar_arrastre)
        self.barra.bind("<B1-Motion>", self.arrastrar)
        self.lbl_titulo.bind("<Button-1>", self.iniciar_arrastre)
        self.lbl_titulo.bind("<B1-Motion>", self.arrastrar)

        # --- ÁREA DE TEXTO PRINCIPAL ---
        self.texto_area = tk.Text(
            self.marco,
            width=36,
            height=9,
            font=("Segoe UI", 10),
            bg="#ffffff",
            fg="#111111",
            bd=0,
            wrap="word",
        )
        # Configurar estilos visuales (tags) para el chat y las *acciones*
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

        # --- BOTÓN GUARDAR ROLE (Solo visible en modo config) ---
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

        # --- ENTRADA DE MENSAJES Y ACCIONES (Solo visible en modo Chat IA) ---
        self.marco_input = tk.Frame(self.marco, bg="#ffffff")

        # Selector de actor: alterna entre acción/mensaje del Usuario (👤) o del Personaje/IA (🎭)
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

        # Botón rápido para insertar *acción*
        self.btn_accion = tk.Button(
            self.marco_input,
            text="✨",
            bg="#f3e8ff",
            fg="#7e22ce",
            bd=0,
            padx=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self.insertar_accion,
        )
        self.btn_accion.pack(side="left", padx=(0, 4))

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
        # Atajo Alt+A para envolver o insertar *acción* rápidamente
        self.entrada_chat.bind("<Alt-a>", self.insertar_accion)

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

        self.root.geometry("+150+150")

    def alternar_actor(self):
        """Alterna entre acción/mensaje del Usuario (👤 Tú) o acción que realiza la IA hacia ti (🎭 IA)."""
        if not self.api_key:
            return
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
        """Inserta * * con el cursor en medio o envuelve el texto seleccionado/escrito en asteriscos."""
        if not self.api_key:
            return "break"

        texto_actual = self.entrada_chat.get()
        try:
            # Si hay texto seleccionado, lo envuelve en *asteriscos*
            inicio = self.entrada_chat.index("sel.first")
            fin = self.entrada_chat.index("sel.last")
            seleccion = self.entrada_chat.get()[inicio:fin]
            self.entrada_chat.delete(inicio, fin)
            self.entrada_chat.insert(inicio, f"*{seleccion}*")
        except tk.TclError:
            # Si no hay selección pero ya escribió algo sin asteriscos, lo envuelve
            if (
                texto_actual.strip()
                and not texto_actual.startswith("*")
                and not texto_actual.endswith("*")
            ):
                self.entrada_chat.delete(0, "end")
                self.entrada_chat.insert(0, f"*{texto_actual.strip()}*")
            else:
                # Inserta ** en la posición del cursor y deja el cursor en el centro
                pos = self.entrada_chat.index("insert")
                self.entrada_chat.insert(pos, "**")
                self.entrada_chat.icursor(pos + 1)

        self.entrada_chat.focus()
        return "break"

    def abrir_config_role(self):
        if self.modo == "nota":
            self.contenido_nota = self.texto_area.get("1.0", "end-1c")

        self.modo = "config"
        self.lbl_titulo.config(text="🎭 Editar Prompt Role")
        self.btn_modo.config(text="🤖 Chat IA", bg="#fce7f3", fg="#9d174d")

        self.marco_input.pack_forget()
        self.texto_area.config(state="normal", bg="#fefce8", fg="#111111")
        self.texto_area.delete("1.0", "end")
        self.texto_area.insert("1.0", self.system_prompt)
        self.btn_guardar_role.pack(fill="x", pady=(6, 0))
        self.texto_area.focus()

    def guardar_role(self):
        nuevo_role = self.texto_area.get("1.0", "end-1c").strip()
        if nuevo_role:
            self.system_prompt = nuevo_role

        # Reiniciar historial con el nuevo system prompt + soporte de acciones
        self.historial = [
            {
                "role": "system",
                "content": self.system_prompt + self.regla_acciones,
            }
        ]
        self.btn_guardar_role.pack_forget()

        # Pasar directamente al chat para probar el nuevo role
        self.modo = "nota"
        self.alternar_modo()

    def alternar_modo(self):
        self.btn_guardar_role.pack_forget()

        if self.modo == "nota":
            # Si venimos de nota, guardamos el texto antes de cambiar
            if self.lbl_titulo.cget("text") == "📝 Nota":
                self.contenido_nota = self.texto_area.get("1.0", "end-1c")

            self.modo = "ia"
            self.lbl_titulo.config(text="🤖 Chat Groq")
            self.btn_modo.config(
                text="📝 Nota", bg="#fef3c7", fg="#92400e"
            )

            self.texto_area.config(state="normal", bg="#fff1f2")
            self.texto_area.delete("1.0", "end")

            if not self.api_key:
                self.texto_area.insert(
                    "1.0",
                    "🔑 Pega tu API Key de Groq abajo y presiona Enter:\n",
                    "sistema",
                )
                self.entrada_chat.config(show="*")
            else:
                self.texto_area.insert(
                    "1.0",
                    "✅ Role activo. Usa ✨ o *asteriscos* para acciones.\n\n",
                    "sistema",
                )
                self.entrada_chat.config(show="")

            self.texto_area.config(state="disabled")
            self.marco_input.pack(fill="x", pady=(6, 0))
            self.entrada_chat.focus()
        else:
            self.modo = "nota"
            self.lbl_titulo.config(text="📝 Nota")
            self.btn_modo.config(text="🤖 Chat IA", bg="#fce7f3", fg="#9d174d")

            self.marco_input.pack_forget()
            self.texto_area.config(state="normal", bg="#ffffff")
            self.texto_area.delete("1.0", "end")
            self.texto_area.insert("1.0", self.contenido_nota)

    def procesar_envio(self, event=None):
        mensaje = self.entrada_chat.get().strip()
        if not mensaje:
            return

        self.entrada_chat.delete(0, "end")

        # Si aún no hay API Key, el primer mensaje se guarda como clave
        if not self.api_key:
            self.api_key = mensaje
            self.cliente_groq = Groq(api_key=self.api_key)
            self.entrada_chat.config(show="")
            self.agregar_mensaje_sistema(
                "✅ API Key guardada. ¡Ya puedes chatear y usar *acciones*!\n\n"
            )
            return

        # Si el modo está en "🎭 IA", la IA REALIZA esa acción hacia el usuario
        if self.actor_actual == "personaje":
            accion_de_ia = mensaje
            if not (
                accion_de_ia.startswith("*") and accion_de_ia.endswith("*")
            ):
                accion_de_ia = f"*{accion_de_ia}*"

            # Mostrarlo en el chat como acción del personaje
            self.agregar_narracion_hacia_ia(accion_de_ia)

            # Indicarle al modelo que ÉL (la IA) es quien acaba de hacer esa acción hacia el usuario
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
                f" hace el usuario ni hablar de él en tercera persona, en un"
                f" párrafo breve.]"
            )
            self.historial.append({"role": "user", "content": prompt_actor})

            # Volver automáticamente al modo Usuario después de enviar la acción
            self.alternar_actor()
            threading.Thread(target=self.consultar_groq, daemon=True).start()
            return

        self.agregar_mensaje_formateado("Tú", mensaje)

        # Si el usuario incluye una acción hacia la IA (*...*), reforzar que responda iniciando con su reacción física
        if "*" in mensaje:
            contenido_envio = (
                f"{mensaje}\n"
                f"[Nota: Inicia SIEMPRE tu respuesta con una acción entre"
                f" asteriscos recibiendo o reaccionando directamente a la"
                f" acción del usuario (por ejemplo, si dice '*le da una rosa*',"
                f" empieza con '*sostiene la rosa de tus manos*').]"
            )
        else:
            contenido_envio = mensaje

        self.historial.append({"role": "user", "content": contenido_envio})

        threading.Thread(target=self.consultar_groq, daemon=True).start()

    def consultar_groq(self):
        try:
            completado = self.cliente_groq.chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=self.historial,
                temperature=0.75,
                max_tokens=2048,
            )
            respuesta = completado.choices[0].message.content or ""
            self.historial.append({"role": "assistant", "content": respuesta})
            self.root.after(
                0, self.agregar_mensaje_formateado, "IA", respuesta
            )
        except Exception as e:
            self.api_key = ""
            self.root.after(0, lambda: self.entrada_chat.config(show="*"))
            self.root.after(
                0,
                self.agregar_mensaje_sistema,
                f"❌ Error con la API Key: {e}\n🔑 Pega una API Key válida"
                " abajo:\n\n",
            )

    def agregar_mensaje_sistema(self, texto):
        self.texto_area.config(state="normal")
        self.texto_area.insert("end", texto, "sistema")
        self.texto_area.see("end")
        self.texto_area.config(state="disabled")

    def agregar_narracion_hacia_ia(self, texto_accion):
        """Muestra en el chat una acción o evento que recibe el personaje."""
        self.texto_area.config(state="normal")
        self.texto_area.insert("end", f"✨ {texto_accion}\n\n", "narracion_ia")
        self.texto_area.see("end")
        self.texto_area.config(state="disabled")

    def agregar_mensaje_formateado(self, emisor, contenido):
        """Inserta el mensaje resaltando en cursiva y morado todo lo que esté entre *asteriscos*."""
        self.texto_area.config(state="normal")

        tag_emisor = "emisor_tu" if emisor == "Tú" else "emisor_ia"
        self.texto_area.insert("end", f"{emisor}: ", tag_emisor)

        # Dividir el texto buscando segmentos entre *asteriscos*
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