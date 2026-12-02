import tkinter as tk

import win32api
import win32con
import win32gui

# --- APARIENCIA DEL CUADRITO (ajusta a tu gusto) ---
ANCHO_CUADRO = 300      # ancho total en píxeles
ALTO_CUADRO = 170       # alto total (barra + ventana)
ALTO_BARRA = 26         # alto de la barra de título propia
OPACIDAD = 0.85         # opacidad normal
OPACIDAD_OJO = 0.35     # opacidad al pulsar el ojo 👁
QUITAR_BORDE = True     # quita el título/borde original para usar solo nuestra barra
COLOR_BARRA = "#7f1d1d"
TAM_AGARRE = 16         # tamaño del agarre de redimensionado (esquina inferior derecha)
ANCHO_MIN = 140         # tamaño mínimo al redimensionar
ALTO_MIN = 60

ESTILO_BORDE = win32con.WS_CAPTION | win32con.WS_THICKFRAME


class VentanaFijada:
    """La ventana real, reducida y semitransparente, con una barra propia."""

    def __init__(self, app, hwnd, titulo):
        self.app = app
        self.hwnd = hwnd
        self.oculta = False
        self.tenue = False

        # Si está maximizada/minimizada, restaurarla antes de medirla
        if win32gui.IsIconic(hwnd) or (
            win32gui.GetWindowPlacement(hwnd)[1] == win32con.SW_SHOWMAXIMIZED
        ):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)

        # --- Guardar estado original ---
        izq, arr, der, aba = win32gui.GetWindowRect(hwnd)
        self.rect_orig = (izq, arr, der - izq, aba - arr)
        self.estilo_orig = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
        self.exestilo_orig = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        self.era_layered = bool(self.exestilo_orig & win32con.WS_EX_LAYERED)
        self.alpha_orig = 255
        if self.era_layered:
            try:
                _, self.alpha_orig, _ = win32gui.GetLayeredWindowAttributes(hwnd)
            except Exception:
                self.alpha_orig = 255

        # --- Aplicar apariencia de cuadrito ---
        if QUITAR_BORDE:
            win32gui.SetWindowLong(
                hwnd, win32con.GWL_STYLE, self.estilo_orig & ~ESTILO_BORDE
            )
        win32gui.SetWindowLong(
            hwnd, win32con.GWL_EXSTYLE, self.exestilo_orig | win32con.WS_EX_LAYERED
        )
        self._aplicar_alpha(OPACIDAD)

        x = max(izq, 0)
        y = max(arr, ALTO_BARRA)
        win32gui.SetWindowPos(
            hwnd,
            win32con.HWND_TOPMOST,
            x,
            y + 0,
            ANCHO_CUADRO,
            ALTO_CUADRO - ALTO_BARRA,
            win32con.SWP_FRAMECHANGED | win32con.SWP_NOACTIVATE,
        )

        # --- Barra propia (pegada encima de la ventana) ---
        self.barra = tk.Toplevel(app.root)
        self.barra.overrideredirect(True)
        self.barra.attributes("-topmost", True)
        self.barra.attributes("-alpha", OPACIDAD)
        self.barra.config(bg=COLOR_BARRA)
        self.barra.geometry(f"{ANCHO_CUADRO}x{ALTO_BARRA}+{x}+{y - ALTO_BARRA}")

        nombre = (titulo[:26] + "...") if len(titulo) > 26 else titulo
        self.lbl = tk.Label(
            self.barra,
            text=f"📌 {nombre}",
            bg=COLOR_BARRA,
            fg="white",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self.lbl.pack(side="left", padx=6, fill="y")

        self._boton("✕", self.cerrar)
        self.btn_min = self._boton("–", self.alternar_oculta)
        self._boton("👁", self.alternar_ojo)

        # Arrastrar desde la barra mueve la ventana real
        for w in (self.barra, self.lbl):
            w.bind("<ButtonPress-1>", self._ini_arrastre)
            w.bind("<B1-Motion>", self._arrastre)

        self.barra.update()
        self.hwnd_barra = win32gui.GetParent(self.barra.winfo_id()) or self.barra.winfo_id()

        # --- Agarre para redimensionar (esquina inferior derecha) ---
        self.agarre = tk.Toplevel(app.root)
        self.agarre.overrideredirect(True)
        self.agarre.attributes("-topmost", True)
        self.agarre.attributes("-alpha", OPACIDAD)
        self.agarre.config(bg=COLOR_BARRA)
        tk.Label(
            self.agarre,
            text="◢",
            bg=COLOR_BARRA,
            fg="white",
            font=("Segoe UI", 8),
            cursor="size_nw_se",
        ).pack(fill="both", expand=True)
        self.agarre.bind("<ButtonPress-1>", lambda e: None)
        self.agarre.bind("<B1-Motion>", self._redimensionar)
        for w in self.agarre.winfo_children():
            w.bind("<B1-Motion>", self._redimensionar)
        self.agarre.update()
        self.hwnd_agarre = win32gui.GetParent(self.agarre.winfo_id()) or self.agarre.winfo_id()
        self.sincronizar()

    # ---------- interfaz ----------
    def _boton(self, texto, comando):
        b = tk.Label(
            self.barra,
            text=texto,
            bg=COLOR_BARRA,
            fg="white",
            font=("Segoe UI Emoji", 9),
            cursor="hand2",
            padx=7,
        )
        b.pack(side="right", fill="y")
        b.bind("<Button-1>", lambda e: comando())
        b.bind("<Enter>", lambda e: b.config(bg="#b91c1c"))
        b.bind("<Leave>", lambda e: b.config(bg=COLOR_BARRA))
        return b

    def _aplicar_alpha(self, valor):
        win32gui.SetLayeredWindowAttributes(
            self.hwnd, 0, int(255 * valor), win32con.LWA_ALPHA
        )

    def _ini_arrastre(self, event):
        izq, arr, _, _ = win32gui.GetWindowRect(self.hwnd)
        self._dx = event.x_root - izq
        self._dy = event.y_root - arr

    def _arrastre(self, event):
        nx = event.x_root - self._dx
        ny = event.y_root - self._dy
        win32gui.SetWindowPos(
            self.hwnd,
            win32con.HWND_TOPMOST,
            nx,
            ny,
            0,
            0,
            win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE,
        )
        self.sincronizar()

    def _redimensionar(self, event):
        izq, arr, _, _ = win32gui.GetWindowRect(self.hwnd)
        nuevo_ancho = max(ANCHO_MIN, event.x_root - izq)
        nuevo_alto = max(ALTO_MIN, event.y_root - arr)
        win32gui.SetWindowPos(
            self.hwnd,
            win32con.HWND_TOPMOST,
            0,
            0,
            nuevo_ancho,
            nuevo_alto,
            win32con.SWP_NOMOVE | win32con.SWP_NOACTIVATE,
        )
        self.sincronizar()

    # ---------- acciones ----------
    def alternar_ojo(self):
        self.tenue = not self.tenue
        valor = OPACIDAD_OJO if self.tenue else OPACIDAD
        self._aplicar_alpha(valor)
        self.barra.attributes("-alpha", valor)
        self.agarre.attributes("-alpha", valor)

    def alternar_oculta(self):
        self.oculta = not self.oculta
        if self.oculta:
            win32gui.ShowWindow(self.hwnd, win32con.SW_HIDE)
            self.agarre.withdraw()
        else:
            win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNOACTIVATE)
            self.agarre.deiconify()
        self.btn_min.config(text="▢" if self.oculta else "–")

    def cerrar(self):
        self.app.liberar_ventana(self.hwnd)

    def sincronizar(self):
        """Mantiene la barra pegada encima de la ventana real."""
        if not win32gui.IsWindow(self.hwnd):
            return
        izq, arr, der, aba = win32gui.GetWindowRect(self.hwnd)
        self.barra.geometry(f"{der - izq}x{ALTO_BARRA}+{izq}+{arr - ALTO_BARRA}")
        self.agarre.geometry(
            f"{TAM_AGARRE}x{TAM_AGARRE}+{der - TAM_AGARRE}+{aba - TAM_AGARRE}"
        )

    def restaurar(self):
        """Devuelve la ventana a su estado original y cierra la barra."""
        if win32gui.IsWindow(self.hwnd):
            if self.oculta:
                win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNOACTIVATE)
            # Opacidad
            if self.era_layered:
                win32gui.SetLayeredWindowAttributes(
                    self.hwnd, 0, self.alpha_orig, win32con.LWA_ALPHA
                )
            else:
                win32gui.SetWindowLong(
                    self.hwnd,
                    win32con.GWL_EXSTYLE,
                    self.exestilo_orig & ~win32con.WS_EX_LAYERED,
                )
            # Estilo, tamaño y posición
            win32gui.SetWindowLong(self.hwnd, win32con.GWL_STYLE, self.estilo_orig)
            x, y, w, h = self.rect_orig
            win32gui.SetWindowPos(
                self.hwnd,
                win32con.HWND_NOTOPMOST,
                x,
                y,
                w,
                h,
                win32con.SWP_FRAMECHANGED | win32con.SWP_NOACTIVATE,
            )
        for w in (self.barra, self.agarre):
            try:
                w.destroy()
            except tk.TclError:
                pass


class PinDeskArrastrable:

    def __init__(self, root):
        self.root = root
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)

        color_transp = "#123456"
        self.root.config(bg=color_transp)
        self.root.attributes("-transparentcolor", color_transp)

        # Ventanas fijadas: {hwnd: VentanaFijada}
        self.fijadas = {}
        self.arrastrando_pin = False

        # --- BOTÓN PIN FLOTANTE ---
        self.canvas = tk.Canvas(
            self.root,
            width=54,
            height=54,
            bg=color_transp,
            highlightthickness=0,
            cursor="hand2",
        )
        self.canvas.pack()

        self.circulo = self.canvas.create_oval(
            4, 4, 50, 50, fill="#ef4444", outline="#ffffff", width=2
        )
        self.icono = self.canvas.create_text(
            27, 27, text="📌", font=("Segoe UI Emoji", 18), fill="white"
        )

        self.canvas.bind("<ButtonPress-1>", self.iniciar_apuntado)
        self.canvas.bind("<B1-Motion>", self.durante_apuntado)
        self.canvas.bind("<ButtonRelease-1>", self.soltar_pin)
        self.canvas.bind("<Button-3>", self.mostrar_menu)

        ancho_pantalla = self.root.winfo_screenwidth()
        self.root.geometry(f"+{ancho_pantalla - 90}+60")

        self.vigilar_ventanas()
        self.sincronizar_barras()

    # ---------- apuntar con el pin ----------
    def iniciar_apuntado(self, event):
        self.arrastrando_pin = True
        self.canvas.itemconfig(self.circulo, fill="#22c55e")
        self.canvas.itemconfig(self.icono, text="🎯")

    def durante_apuntado(self, event):
        if self.arrastrando_pin:
            self.root.geometry(f"+{event.x_root - 27}+{event.y_root - 27}")

    def soltar_pin(self, event):
        if not self.arrastrando_pin:
            return

        self.arrastrando_pin = False
        self.canvas.itemconfig(self.circulo, fill="#ef4444")
        self.canvas.itemconfig(self.icono, text="📌")

        self.root.withdraw()
        self.root.update()

        x, y = win32api.GetCursorPos()
        hwnd_bajo_cursor = win32gui.WindowFromPoint((x, y))
        hwnd_principal = win32gui.GetAncestor(hwnd_bajo_cursor, win32con.GA_ROOT)

        self.root.deiconify()

        if hwnd_principal and win32gui.IsWindowVisible(hwnd_principal):
            # Si se suelta sobre una de nuestras barras, no hacer nada
            if any(
                hwnd_principal in (f.hwnd_barra, f.hwnd_agarre)
                for f in self.fijadas.values()
            ):
                return
            titulo = win32gui.GetWindowText(hwnd_principal)
            if titulo and titulo != "Program Manager":
                self.alternar_fijado(hwnd_principal, titulo)

    # ---------- fijar / soltar ----------
    def alternar_fijado(self, hwnd, titulo):
        if hwnd not in self.fijadas:
            self.fijadas[hwnd] = VentanaFijada(self, hwnd, titulo)
            self.destello_confirmacion("#3b82f6", "✅")
        else:
            self.liberar_ventana(hwnd)
            self.destello_confirmacion("#f59e0b", "🔓")

    def liberar_ventana(self, hwnd):
        fijada = self.fijadas.pop(hwnd, None)
        if fijada:
            fijada.restaurar()

    def liberar_todas(self):
        for hwnd in list(self.fijadas.keys()):
            self.liberar_ventana(hwnd)
        self.destello_confirmacion("#f59e0b", "🔓")

    def destello_confirmacion(self, color, emoji):
        self.canvas.itemconfig(self.circulo, fill=color)
        self.canvas.itemconfig(self.icono, text=emoji)
        self.root.after(
            700,
            lambda: (
                self.canvas.itemconfig(self.circulo, fill="#ef4444"),
                self.canvas.itemconfig(self.icono, text="📌"),
            ),
        )

    # ---------- menú ----------
    def mostrar_menu(self, event):
        menu = tk.Menu(
            self.root,
            tearoff=0,
            bg="#1e1e2e",
            fg="#cdd6f4",
            activebackground="#ef4444",
            activeforeground="white",
        )

        if self.fijadas:
            menu.add_command(
                label="📌 Ventanas fijadas (clic para soltar):",
                state="disabled",
            )
            for hwnd in list(self.fijadas.keys()):
                titulo = win32gui.GetWindowText(hwnd) or "(sin título)"
                nombre_corto = (titulo[:28] + "...") if len(titulo) > 28 else titulo
                menu.add_command(
                    label=f"  🔓 {nombre_corto}",
                    command=lambda h=hwnd: self.liberar_ventana(h),
                )
            menu.add_separator()
            menu.add_command(label="🧹 Soltar todas", command=self.liberar_todas)
        else:
            menu.add_command(
                label="Arrastra 📌 sobre una ventana para fijarla",
                state="disabled",
            )

        menu.add_separator()
        menu.add_command(label="✕ Cerrar PinDesk", command=self.cerrar_app)
        menu.tk_popup(event.x_root, event.y_root)

    # ---------- vigilancia ----------
    def sincronizar_barras(self):
        for f in list(self.fijadas.values()):
            f.sincronizar()
        self.root.after(40, self.sincronizar_barras)

    def vigilar_ventanas(self):
        for hwnd, f in list(self.fijadas.items()):
            if not win32gui.IsWindow(hwnd):
                del self.fijadas[hwnd]
                for w in (f.barra, f.agarre):
                    try:
                        w.destroy()
                    except tk.TclError:
                        pass
                continue
            # Evita que se minimice (ej. Win + D)
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                win32gui.SetWindowPos(
                    hwnd,
                    win32con.HWND_TOPMOST,
                    0,
                    0,
                    0,
                    0,
                    win32con.SWP_NOMOVE
                    | win32con.SWP_NOSIZE
                    | win32con.SWP_NOACTIVATE,
                )
        self.root.after(400, self.vigilar_ventanas)

    def cerrar_app(self):
        self.liberar_todas()
        self.root.destroy()


if __name__ == "__main__":
    ventana = tk.Tk()
    app = PinDeskArrastrable(ventana)
    ventana.mainloop()
