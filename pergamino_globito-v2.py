import re
import tkinter as tk


class PergaminoGlobitoToggle:

    def __init__(self, root):
        self.root = root
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)

        # Niveles de transparencia (opacidad de ventana)
        self.niveles_alpha = [0.90, 0.75, 0.58, 0.42]
        self.idx_alpha = 0
        self.root.attributes("-alpha", self.niveles_alpha[self.idx_alpha])

        self.plegado = False
        self.porcentaje_zoom = 100
        self.fuente_base = 10

        # Estados de las palabras:
        # seleccionadas_editar: palabras marcadas para escribirles algo nuevo
        # palabras_guardadas: {tag_id: {"orig": str, "nuevo": str, "mostrando_nuevo": bool}}
        self.seleccionadas_editar = {}
        self.palabras_guardadas = {}
        self.inputs_edicion = {}

        # Paleta japonesa compacta (Washi, Matcha, Bermellón)
        self.bg_washi = "#F5F0E6"
        self.bg_madera = "#2C1E16"
        self.fg_tinta = "#1F1A17"
        self.accent_bermellon = "#C0392B"
        self.accent_matcha = "#4A7C59"
        self.borde_washi = "#D8CFC0"

        # Contenedor principal tipo globito compacto
        self.marco = tk.Frame(
            self.root,
            bg=self.bg_washi,
            bd=1,
            relief="solid",
            highlightbackground=self.accent_bermellon,
            highlightthickness=1,
            padx=6,
            pady=4,
        )
        self.marco.pack()

        # --- MINI BARRA SUPERIOR ---
        self.barra = tk.Frame(self.marco, bg=self.bg_madera, cursor="fleur")
        self.barra.pack(fill="x", pady=(0, 4))

        self.lbl_titulo = tk.Label(
            self.barra,
            text="⛩️ 言霊",
            bg=self.bg_madera,
            fg="#F5F0E6",
            font=("Yu Gothic UI", 8, "bold"),
        )
        self.lbl_titulo.pack(side="left", padx=4)

        btn_cerrar = tk.Button(
            self.barra,
            text="✕",
            bg=self.bg_madera,
            fg="#E74C3C",
            bd=0,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=self.root.destroy,
        )
        btn_cerrar.pack(side="right", padx=3)

        self.btn_plegar = tk.Button(
            self.barra,
            text="−",
            bg=self.bg_madera,
            fg="#F5F0E6",
            bd=0,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=self.alternar_plegado,
        )
        self.btn_plegar.pack(side="right", padx=3)

        btn_alpha = tk.Button(
            self.barra,
            text="👁",
            bg=self.bg_madera,
            fg="#F5F0E6",
            bd=0,
            font=("Segoe UI Emoji", 8),
            cursor="hand2",
            command=self.cambiar_transparencia,
        )
        btn_alpha.pack(side="right", padx=2)

        # Arrastrar ventana
        for w in (self.barra, self.lbl_titulo):
            w.bind("<Button-1>", self.iniciar_arrastre)
            w.bind("<B1-Motion>", self.arrastrar)

        # Cuerpo plegable
        self.cuerpo = tk.Frame(self.marco, bg=self.bg_washi)
        self.cuerpo.pack(fill="both", expand=True)

        self.mostrar_pantalla_inicio()
        self.root.geometry("+120+120")

    def limpiar_cuerpo(self):
        for w in self.cuerpo.winfo_children():
            w.destroy()

    def cambiar_transparencia(self):
        self.idx_alpha = (self.idx_alpha + 1) % len(self.niveles_alpha)
        self.root.attributes("-alpha", self.niveles_alpha[self.idx_alpha])

    def alternar_plegado(self):
        if not self.plegado:
            self.cuerpo.pack_forget()
            self.btn_plegar.config(text="+")
            self.plegado = True
        else:
            self.cuerpo.pack(fill="both", expand=True)
            self.btn_plegar.config(text="−")
            self.plegado = False

    # ==========================================
    # PANTALLA 1: ESCRIBIR TEXTO BASE
    # ==========================================
    def mostrar_pantalla_inicio(self):
        self.limpiar_cuerpo()
        self.seleccionadas_editar.clear()
        self.palabras_guardadas.clear()

        self.entrada_texto = tk.Text(
            self.cuerpo,
            width=28,
            height=4,
            font=("Georgia", 9),
            bg="#FAF7F2",
            fg=self.fg_tinta,
            insertbackground=self.accent_bermellon,
            bd=1,
            relief="solid",
            wrap="word",
            padx=4,
            pady=4,
        )
        self.entrada_texto.insert(
            "1.0",
            "Bajo los cerezos en flor de Kioto, el viento suave susurra"
            " antiguos poemas mientras el té matcha reposa.",
        )
        self.entrada_texto.pack(pady=(0, 4))

        btn_iniciar = tk.Button(
            self.cuerpo,
            text="🖌️ Abrir Pergamino",
            bg=self.accent_bermellon,
            fg="white",
            font=("Yu Gothic UI", 8, "bold"),
            bd=0,
            padx=8,
            pady=2,
            cursor="hand2",
            command=self.iniciar_pergamino,
        )
        btn_iniciar.pack()

    # ==========================================
    # PANTALLA 2: GLOBITO CON TOGGLE Y EDICIÓN OPCIONAL
    # ==========================================
    def iniciar_pergamino(self):
        texto_crudo = self.entrada_texto.get("1.0", "end-1c").strip()
        if not texto_crudo:
            return

        self.limpiar_cuerpo()

        # Ayuda ultra breve
        lbl_tip = tk.Label(
            self.cuerpo,
            text="Clic: alternar / editar · Clic der: reescribir",
            bg=self.bg_washi,
            fg="#6E655F",
            font=("Segoe UI", 7),
        )
        lbl_tip.pack(pady=(0, 2))

        # Calcular altura justa según longitud del texto
        lineas_est = max(2, min(7, (len(texto_crudo) // 30) + 1))

        self.area_texto = tk.Text(
            self.cuerpo,
            width=28,
            height=lineas_est,
            font=("Georgia", self.calcular_tamano_fuente()),
            bg="#FAF7F2",
            fg=self.fg_tinta,
            bd=1,
            relief="solid",
            wrap="word",
            padx=5,
            pady=4,
            cursor="hand2",
        )
        self.area_texto.pack(pady=(0, 4))

        tokens = re.split(r"(\s+)", texto_crudo)
        for idx, token in enumerate(tokens):
            if token.strip():
                tag_id = f"pal_{idx}"
                self.area_texto.insert("end", token, (tag_id,))
                # Clic izquierdo: toggle si ya fue escrita, o seleccionar para escribir si es nueva
                self.area_texto.tag_bind(
                    tag_id,
                    "<Button-1>",
                    lambda e, t=tag_id, orig=token: self.clic_izquierdo_palabra(t, orig),
                )
                # Clic derecho: forzar edición aunque ya tenga texto guardado
                self.area_texto.tag_bind(
                    tag_id,
                    "<Button-3>",
                    lambda e, t=tag_id, orig=token: self.forzar_edicion_palabra(t, orig),
                )
            else:
                self.area_texto.insert("end", token)

        self.area_texto.config(state="disabled")

        # --- Mini barra inferior ---
        barra_inf = tk.Frame(self.cuerpo, bg=self.bg_washi)
        barra_inf.pack(fill="x")

        tk.Button(
            barra_inf,
            text="−",
            bg=self.borde_washi,
            fg=self.fg_tinta,
            bd=0,
            padx=4,
            font=("Segoe UI", 7, "bold"),
            cursor="hand2",
            command=lambda: self.cambiar_zoom(-10),
        ).pack(side="left")

        self.lbl_zoom = tk.Label(
            barra_inf,
            text=f"{self.porcentaje_zoom}%",
            bg=self.bg_washi,
            fg="#6E655F",
            font=("Segoe UI", 7),
            width=4,
        )
        self.lbl_zoom.pack(side="left")

        tk.Button(
            barra_inf,
            text="+",
            bg=self.borde_washi,
            fg=self.fg_tinta,
            bd=0,
            padx=4,
            font=("Segoe UI", 7, "bold"),
            cursor="hand2",
            command=lambda: self.cambiar_zoom(10),
        ).pack(side="left")

        tk.Button(
            barra_inf,
            text="🎋 Nuevo",
            bg=self.borde_washi,
            fg=self.accent_bermellon,
            bd=0,
            padx=6,
            font=("Yu Gothic UI", 7, "bold"),
            cursor="hand2",
            command=self.mostrar_pantalla_inicio,
        ).pack(side="right")

        # Panel dinámico para escribir sobre palabras (solo aparece cuando se selecciona alguna)
        self.panel_edicion = tk.Frame(
            self.cuerpo,
            bg="#EFE8DC",
            bd=1,
            relief="solid",
            padx=4,
            pady=4,
        )

    def clic_izquierdo_palabra(self, tag_id, texto_original):
        # 1. Si la palabra ya tiene algo escrito guardado -> HACE TOGGLE (Original <-> Escrito)
        if tag_id in self.palabras_guardadas:
            datos = self.palabras_guardadas[tag_id]
            if datos["mostrando_nuevo"]:
                # Pasar a palabra original (mantiene fondo sutil para recordar que tiene toggle)
                self.reemplazar_texto_tag(tag_id, datos["orig"])
                self.area_texto.tag_config(
                    tag_id,
                    foreground=self.fg_tinta,
                    background="#E6DFD3",
                    underline=True,
                )
                datos["mostrando_nuevo"] = False
            else:
                # Volver a lo que el usuario escribió
                self.reemplazar_texto_tag(tag_id, datos["nuevo"])
                self.area_texto.tag_config(
                    tag_id,
                    foreground=self.accent_bermellon,
                    background="#F9EBEA",
                    underline=False,
                )
                datos["mostrando_nuevo"] = True
            return

        # 2. Si aún no tiene texto guardado -> Seleccionar / deseleccionar para escribir
        if tag_id in self.seleccionadas_editar:
            del self.seleccionadas_editar[tag_id]
            self.area_texto.tag_config(
                tag_id,
                foreground=self.fg_tinta,
                background="",
                underline=False,
            )
        else:
            self.seleccionadas_editar[tag_id] = texto_original
            self.area_texto.tag_config(
                tag_id,
                foreground="white",
                background=self.accent_matcha,
                underline=False,
            )

        self.actualizar_panel_edicion()

    def forzar_edicion_palabra(self, tag_id, texto_original):
        # Permite volver a editar o borrar lo escrito si el usuario lo desea (clic derecho)
        if tag_id in self.seleccionadas_editar:
            del self.seleccionadas_editar[tag_id]
            if tag_id in self.palabras_guardadas:
                datos = self.palabras_guardadas[tag_id]
                if datos["mostrando_nuevo"]:
                    self.area_texto.tag_config(
                        tag_id,
                        foreground=self.accent_bermellon,
                        background="#F9EBEA",
                        underline=False,
                    )
                else:
                    self.area_texto.tag_config(
                        tag_id,
                        foreground=self.fg_tinta,
                        background="#E6DFD3",
                        underline=True,
                    )
            else:
                self.area_texto.tag_config(
                    tag_id,
                    foreground=self.fg_tinta,
                    background="",
                    underline=False,
                )
        else:
            self.seleccionadas_editar[tag_id] = texto_original
            self.area_texto.tag_config(
                tag_id,
                foreground="white",
                background=self.accent_matcha,
                underline=False,
            )

        self.actualizar_panel_edicion()

    def actualizar_panel_edicion(self):
        for w in self.panel_edicion.winfo_children():
            w.destroy()
        self.inputs_edicion.clear()

        if not self.seleccionadas_editar:
            self.panel_edicion.pack_forget()
            return

        self.panel_edicion.pack(fill="x", pady=(4, 0))

        for tag_id, orig in self.seleccionadas_editar.items():
            fila = tk.Frame(self.panel_edicion, bg="#EFE8DC")
            fila.pack(fill="x", pady=1)

            etiqueta = orig if len(orig) <= 10 else orig[:9] + "…"
            tk.Label(
                fila,
                text=f"「{etiqueta}」",
                bg="#EFE8DC",
                fg=self.accent_bermellon,
                font=("Yu Gothic UI", 7, "bold"),
                width=11,
                anchor="e",
            ).pack(side="left", padx=(0, 3))

            entrada = tk.Entry(
                fila,
                font=("Segoe UI Emoji", 8),
                bg="#FAF7F2",
                fg=self.fg_tinta,
                bd=1,
                relief="solid",
            )
            # Si ya tenía algo escrito antes, precargarlo para editarlo cómodo
            if tag_id in self.palabras_guardadas:
                entrada.insert(0, self.palabras_guardadas[tag_id]["nuevo"])

            entrada.pack(side="left", fill="x", expand=True)
            entrada.bind("<Return>", lambda e: self.guardar_cambios())
            self.inputs_edicion[tag_id] = entrada

        primer_input = next(iter(self.inputs_edicion.values()))
        primer_input.focus()

        tk.Button(
            self.panel_edicion,
            text="💮 Estampar",
            bg=self.accent_bermellon,
            fg="white",
            font=("Yu Gothic UI", 7, "bold"),
            bd=0,
            padx=8,
            pady=2,
            cursor="hand2",
            command=self.guardar_cambios,
        ).pack(pady=(4, 0))

    def guardar_cambios(self):
        for tag_id, entrada in self.inputs_edicion.items():
            nuevo_texto = entrada.get().strip()
            orig = self.seleccionadas_editar[tag_id]

            if nuevo_texto:
                self.reemplazar_texto_tag(tag_id, nuevo_texto)
                self.palabras_guardadas[tag_id] = {
                    "orig": orig,
                    "nuevo": nuevo_texto,
                    "mostrando_nuevo": True,
                }
                self.area_texto.tag_config(
                    tag_id,
                    foreground=self.accent_bermellon,
                    background="#F9EBEA",
                    underline=False,
                )
            else:
                # Si se deja vacío y se estampa, vuelve a ser una palabra normal sin reemplazo
                self.reemplazar_texto_tag(tag_id, orig)
                if tag_id in self.palabras_guardadas:
                    del self.palabras_guardadas[tag_id]
                self.area_texto.tag_config(
                    tag_id,
                    foreground=self.fg_tinta,
                    background="",
                    underline=False,
                )

        self.seleccionadas_editar.clear()
        self.actualizar_panel_edicion()

    def reemplazar_texto_tag(self, tag_id, nuevo_str):
        self.area_texto.config(state="normal")
        rangos = self.area_texto.tag_ranges(tag_id)
        if rangos:
            inicio, fin = rangos[0], rangos[1]
            self.area_texto.delete(inicio, fin)
            self.area_texto.insert(inicio, nuevo_str, (tag_id,))
        self.area_texto.config(state="disabled")

    def calcular_tamano_fuente(self):
        return max(7, int(self.fuente_base * (self.porcentaje_zoom / 100)))

    def cambiar_zoom(self, delta):
        nuevo = self.porcentaje_zoom + delta
        if 70 <= nuevo <= 150:
            self.porcentaje_zoom = nuevo
            self.lbl_zoom.config(text=f"{self.porcentaje_zoom}%")
            self.area_texto.config(
                font=("Georgia", self.calcular_tamano_fuente())
            )

    def iniciar_arrastre(self, event):
        self.x = event.x
        self.y = event.y

    def arrastrar(self, event):
        x = self.root.winfo_x() + (event.x - self.x)
        y = self.root.winfo_y() + (event.y - self.y)
        self.root.geometry(f"+{x}+{y}")


if __name__ == "__main__":
    ventana = tk.Tk()
    app = PergaminoGlobitoToggle(ventana)
    ventana.mainloop()
