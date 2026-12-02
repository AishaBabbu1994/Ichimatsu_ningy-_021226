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
        self.api_key = ""
        self.cliente_groq = None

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
            " contigo.\n\nMantén respuestas cortas, directas y fáciles de"
            " leer, sin párrafos largos ni rodeos."
        )

        self.historial = [{"role": "system", "content": self.system_prompt}]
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
            width=34,
            height=8,
            font=("Segoe UI", 10),
            bg="#ffffff",
            fg="#111111",
            bd=0,
            wrap="word",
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

        # --- ENTRADA DE MENSAJES (Solo visible en modo Chat IA) ---
        self.marco_input = tk.Frame(self.marco, bg="#ffffff")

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

        # Reiniciar historial con el nuevo system prompt
        self.historial = [{"role": "system", "content": self.system_prompt}]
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
                )
                self.entrada_chat.config(show="*")
            else:
                self.texto_area.insert(
                    "1.0",
                    "✅ Role activo. ¡Escribe abajo para comenzar!\n\n",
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
            self.agregar_mensaje_chat(
                "✅ API Key guardada. ¡Ya puedes chatear con tu role!\n\n"
            )
            return

        self.agregar_mensaje_chat(f"Tú: {mensaje}\n")
        self.historial.append({"role": "user", "content": mensaje})

        threading.Thread(target=self.consultar_groq, daemon=True).start()

    def consultar_groq(self):
        try:
            completado = self.cliente_groq.chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=self.historial,
                temperature=0.7,
                max_tokens=512,
            )
            respuesta = completado.choices[0].message.content
            self.historial.append({"role": "assistant", "content": respuesta})
            self.root.after(
                0, self.agregar_mensaje_chat, f"IA: {respuesta}\n\n"
            )
        except Exception as e:
            self.api_key = ""
            self.root.after(0, lambda: self.entrada_chat.config(show="*"))
            self.root.after(
                0,
                self.agregar_mensaje_chat,
                f"❌ Error con la API Key: {e}\n🔑 Pega una API Key válida"
                " abajo:\n\n",
            )

    def agregar_mensaje_chat(self, texto):
        self.texto_area.config(state="normal")
        self.texto_area.insert("end", texto)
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
