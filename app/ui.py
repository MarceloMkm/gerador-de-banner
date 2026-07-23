"""Interface desktop para geração de banners SYSC."""

from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk, simpledialog
from PIL import Image, ImageTk, ImageGrab

from app.pdf_generator import BannerData, generate_banner_pdf_fixed, get_default_output_path

APP_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = APP_DIR / "assets"
DEFAULT_LOGO = ASSETS_DIR / "logo_sysc.png"


class BannerApp(tk.Tk):
    COLOR_MAP = {
        "Preto": "#333333",
        "Azul SYSC": "#1B2A6B",
        "Laranja SYSC": "#C86B2A",
        "Cinza": "#888888",
        "Vermelho": "#D32F2F",
        "Verde": "#388E3C"
    }

    def __init__(self) -> None:
        super().__init__()
        self.title("SYSC - Gerador de Banner A4")
        self.geometry("900x950")
        self.minsize(850, 880)
        self.configure(bg="#F4F6FA")

        self.elements = {}
        self.selected_item_id = None
        self.selection_box_id = None
        self.drag_start_x = 0
        self.drag_start_y = 0
        
        # State control flag to prevent infinite loops during sidebar update
        self._updating_sidebar = False

        # Text properties variables
        self.text_var = tk.StringVar(value="Texto Personalizado")
        self.font_size_var = tk.IntVar(value=14)
        self.color_var = tk.StringVar(value="Preto")

        # Traces for real-time text updates
        self.text_var.trace_add("write", self._on_sidebar_text_change)
        self.font_size_var.trace_add("write", self._on_sidebar_font_size_change)
        self.color_var.trace_add("write", self._on_sidebar_color_change)

        self._build_ui()
        self._bind_events()

    def _build_ui(self) -> None:
        # Style configurations
        style = ttk.Style()
        style.configure("TButton", font=("Segoe UI", 10), padding=6)
        style.configure("Action.TButton", font=("Segoe UI", 10, "bold"), padding=6)

        # Main wrapper frame
        main_frame = ttk.Frame(self, padding=0)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 1. Left Sidebar (Controls)
        sidebar = tk.Frame(main_frame, width=280, bg="#FFFFFF", bd=0, highlightthickness=0)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False) # Keep width fixed

        # Title/Logo section inside sidebar
        title_label = tk.Label(
            sidebar,
            text="Editor de Banner A4",
            font=("Segoe UI", 14, "bold"),
            bg="#FFFFFF",
            fg="#1B2A6B"
        )
        title_label.pack(anchor=tk.W, padx=16, pady=(20, 4))

        subtitle_label = tk.Label(
            sidebar,
            text="Adicione imagens e edite textos posicionando-os livremente na folha.",
            font=("Segoe UI", 9),
            bg="#FFFFFF",
            fg="#666666",
            wraplength=240,
            justify=tk.LEFT
        )
        subtitle_label.pack(anchor=tk.W, padx=16, pady=(0, 16))

        # Buttons Panel
        btn_frame = tk.Frame(sidebar, bg="#FFFFFF")
        btn_frame.pack(fill=tk.X, padx=16)

        add_txt_btn = ttk.Button(btn_frame, text="Adicionar Texto", command=self._add_text)
        add_txt_btn.pack(fill=tk.X, pady=4)

        paste_img_btn = ttk.Button(btn_frame, text="Colar Imagem (Ctrl+V)", command=self._paste_image)
        paste_img_btn.pack(fill=tk.X, pady=4)

        import_img_btn = ttk.Button(btn_frame, text="Importar Imagem...", command=self._import_image_file)
        import_img_btn.pack(fill=tk.X, pady=4)

        clear_btn = ttk.Button(btn_frame, text="Limpar Tudo", command=self._clear_canvas)
        clear_btn.pack(fill=tk.X, pady=4)

        separator1 = tk.Frame(sidebar, height=1, bg="#E8E8E8")
        separator1.pack(fill=tk.X, padx=16, pady=12)

        # 2. Text Properties Control Section (Real-time updates)
        prop_frame = ttk.LabelFrame(sidebar, text=" Propriedades do Texto ", padding=10)
        prop_frame.pack(fill=tk.X, padx=16, pady=4)

        ttk.Label(prop_frame, text="Escreva o texto:").pack(anchor=tk.W, pady=(0, 2))
        self.text_entry = ttk.Entry(prop_frame, textvariable=self.text_var, font=("Segoe UI", 10))
        self.text_entry.pack(fill=tk.X, pady=(0, 8))

        # Size and Color row
        size_color_frame = ttk.Frame(prop_frame)
        size_color_frame.pack(fill=tk.X)
        size_color_frame.columnconfigure(0, weight=1)
        size_color_frame.columnconfigure(1, weight=1)

        ttk.Label(size_color_frame, text="Tamanho:").grid(row=0, column=0, sticky=tk.W, pady=(0, 2))
        self.size_spinbox = ttk.Spinbox(size_color_frame, from_=6, to=120, textvariable=self.font_size_var, width=8)
        self.size_spinbox.grid(row=1, column=0, sticky=tk.W, pady=(0, 8), padx=(0, 4))

        ttk.Label(size_color_frame, text="Cor do Texto:").grid(row=0, column=1, sticky=tk.W, pady=(0, 2))
        self.color_combobox = ttk.Combobox(
            size_color_frame,
            textvariable=self.color_var,
            values=list(self.COLOR_MAP.keys()),
            state="readonly",
            width=12
        )
        self.color_combobox.grid(row=1, column=1, sticky=tk.W, pady=(0, 8))

        custom_color_btn = ttk.Button(prop_frame, text="Selecionar Outra Cor...", command=self._choose_custom_color)
        custom_color_btn.pack(fill=tk.X, pady=(2, 4))

        separator2 = tk.Frame(sidebar, height=1, bg="#E8E8E8")
        separator2.pack(fill=tk.X, padx=16, pady=12)

        # Generate Button
        gen_pdf_btn = ttk.Button(sidebar, text="Gerar PDF A4", style="Action.TButton", command=self._generate_pdf)
        gen_pdf_btn.pack(fill=tk.X, padx=16, pady=4)

        # Instructions / Help section at bottom
        help_frame = tk.Frame(sidebar, bg="#F9FAFC", bd=0, highlightthickness=0)
        help_frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=(16, 20))

        help_title = tk.Label(
            help_frame,
            text="Instruções:",
            font=("Segoe UI", 9, "bold"),
            bg="#F9FAFC",
            fg="#333333"
        )
        help_title.pack(anchor=tk.W, pady=(0, 6))

        instructions = (
            "• Clique e arraste para mover itens.\n\n"
            "• Selecione um texto para editar seu conteúdo, tamanho e cor em tempo real no painel acima.\n\n"
            "• Clique duplo no texto como alternativa rápida para edição.\n\n"
            "• Roda do Mouse (ou teclas + e -) para redimensionar item selecionado.\n\n"
            "• Delete para remover o item selecionado."
        )
        help_text = tk.Label(
            help_frame,
            text=instructions,
            font=("Segoe UI", 9),
            bg="#F9FAFC",
            fg="#555555",
            justify=tk.LEFT,
            wraplength=220
        )
        help_text.pack(anchor=tk.W)

        # 3. Right Canvas Area (Desk background)
        desk_frame = tk.Frame(main_frame, bg="#E8EAF0")
        desk_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # The A4 Canvas sheet
        self.canvas = tk.Canvas(
            desk_frame,
            width=595,
            height=842,
            bg="#FFFFFF",
            bd=0,
            highlightthickness=1,
            highlightbackground="#B0B6C0",
            relief=tk.FLAT
        )
        # Shadow simulation for premium look
        self.canvas.pack(pady=30, padx=30, expand=True)

        # Draw Background Template elements
        self._draw_canvas_background()

    def _draw_canvas_background(self) -> None:
        logo_path = self._resolve_logo_path()
        # Draw background logo
        if logo_path.exists():
            try:
                logo_img = Image.open(logo_path)
                h_target = 35
                w_target = int(logo_img.width * (h_target / logo_img.height))
                logo_resized = logo_img.resize((w_target, h_target), Image.Resampling.LANCZOS)
                self.logo_photo = ImageTk.PhotoImage(logo_resized)
                self.canvas.create_image(
                    42, 42,
                    image=self.logo_photo,
                    anchor=tk.NW,
                    state=tk.DISABLED,
                    tags="background"
                )
            except Exception:
                # Fallback to text if image fails to load
                self.canvas.create_text(
                    42, 42,
                    text="SYSC",
                    font=("Helvetica-Bold", 16),
                    fill="#1B2A6B",
                    anchor=tk.NW,
                    state=tk.DISABLED,
                    tags="background"
                )
        else:
            self.canvas.create_text(
                42, 42,
                text="SYSC",
                font=("Helvetica-Bold", 16),
                fill="#1B2A6B",
                anchor=tk.NW,
                state=tk.DISABLED,
                tags="background"
            )

        # Draw background divider line
        self.canvas.create_line(
            42, 105, 595 - 42, 105,
            fill="#C86B2A",
            width=2,
            state=tk.DISABLED,
            tags="background"
        )

        # Draw background footer text
        self.canvas.create_text(
            595 - 42, 814,
            text="SYSC System Control",
            font=("Helvetica", 8),
            fill="#888888",
            anchor=tk.NE,
            state=tk.DISABLED,
            tags="background"
        )

    def _bind_events(self) -> None:
        # Mouse Canvas bindings
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        
        # Mouse wheel for scaling
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)

        # Keyboard bindings (global)
        self.bind("<Control-v>", self._paste_image)
        self.bind("<Control-V>", self._paste_image)
        self.bind("<Delete>", self._delete_selected)
        self.bind("<plus>", lambda e: self._resize_selected(1.1))
        self.bind("<minus>", lambda e: self._resize_selected(0.9))
        self.bind("<KP_Add>", lambda e: self._resize_selected(1.1))
        self.bind("<KP_Subtract>", lambda e: self._resize_selected(0.9))

    def _get_item_under_cursor(self, x: int, y: int) -> int | None:
        # Find all items overlapping a small box around the cursor
        clicked_items = self.canvas.find_overlapping(x - 1, y - 1, x + 1, y + 1)
        
        # Tkinter outputs items in stacking order (bottom to top).
        # We traverse in reverse to target the visually top-most clicked user element first.
        for item_id in reversed(clicked_items):
            tags = self.canvas.gettags(item_id)
            if "background" in tags or "indicator" in tags:
                continue
            if item_id in self.elements:
                return item_id
        return None

    def _on_click(self, event: tk.Event) -> None:
        item_id = self._get_item_under_cursor(event.x, event.y)
        if item_id:
            self.selected_item_id = item_id
            self.drag_start_x = event.x
            self.drag_start_y = event.y
            self._update_selection_indicator()
            self._sync_sidebar_with_selection()
        else:
            self.selected_item_id = None
            self._update_selection_indicator()

    def _on_drag(self, event: tk.Event) -> None:
        if self.selected_item_id:
            dx = event.x - self.drag_start_x
            dy = event.y - self.drag_start_y
            
            self.canvas.move(self.selected_item_id, dx, dy)
            self.drag_start_x = event.x
            self.drag_start_y = event.y
            self._update_selection_indicator()

    def _on_double_click(self, event: tk.Event) -> None:
        item_id = self._get_item_under_cursor(event.x, event.y)
        if item_id:
            elem = self.elements.get(item_id)
            if elem and elem["type"] == "text":
                new_text = simpledialog.askstring(
                    "Editar Texto",
                    "Digite o novo texto:",
                    initialvalue=elem["content"],
                    parent=self
                )
                if new_text is not None:
                    # Update sidebar entry (which triggers trace update automatically)
                    self.text_var.set(new_text)

    def _on_mouse_wheel(self, event: tk.Event) -> None:
        if not self.selected_item_id:
            return
        if event.delta > 0:
            self._resize_selected(1.1)
        else:
            self._resize_selected(0.9)

    def _update_selection_indicator(self) -> None:
        if self.selection_box_id:
            self.canvas.delete(self.selection_box_id)
            self.selection_box_id = None

        if not self.selected_item_id:
            return

        bbox = self.canvas.bbox(self.selected_item_id)
        if bbox:
            x1, y1, x2, y2 = bbox
            self.selection_box_id = self.canvas.create_rectangle(
                x1 - 3, y1 - 3, x2 + 3, y2 + 3,
                outline="#C86B2A",
                width=1.5,
                dash=(4, 4),
                state=tk.DISABLED,
                tags="indicator"
            )

    def _sync_sidebar_with_selection(self) -> None:
        if not self.selected_item_id:
            return
        elem = self.elements.get(self.selected_item_id)
        if elem and elem["type"] == "text":
            self._updating_sidebar = True
            
            # Set entry text
            self.text_var.set(elem["content"])
            # Set size spinbox
            self.font_size_var.set(elem["font_size"])
            
            # Map hex back to color name
            hex_color = elem.get("color", "#333333")
            color_name = hex_color
            for name, hex_val in self.COLOR_MAP.items():
                if hex_val.lower() == hex_color.lower():
                    color_name = name
                    break
            self.color_var.set(color_name)
            
            self._updating_sidebar = False

    def _on_sidebar_text_change(self, *args) -> None:
        if self._updating_sidebar or not self.selected_item_id:
            return
        elem = self.elements.get(self.selected_item_id)
        if elem and elem["type"] == "text":
            new_text = self.text_var.get()
            elem["content"] = new_text
            self.canvas.itemconfig(self.selected_item_id, text=new_text)
            self._update_selection_indicator()

    def _on_sidebar_font_size_change(self, *args) -> None:
        if self._updating_sidebar or not self.selected_item_id:
            return
        elem = self.elements.get(self.selected_item_id)
        if elem and elem["type"] == "text":
            try:
                new_size = self.font_size_var.get()
                if 6 <= new_size <= 120:
                    elem["font_size"] = new_size
                    self.canvas.itemconfig(
                        self.selected_item_id,
                        font=("Helvetica", new_size)
                    )
                    self._update_selection_indicator()
            except tk.TclError:
                pass

    def _on_sidebar_color_change(self, *args) -> None:
        if self._updating_sidebar or not self.selected_item_id:
            return
        elem = self.elements.get(self.selected_item_id)
        if elem and elem["type"] == "text":
            color_name = self.color_var.get()
            hex_color = self._map_color_name_to_hex(color_name)
            elem["color"] = hex_color
            self.canvas.itemconfig(self.selected_item_id, fill=hex_color)

    def _map_color_name_to_hex(self, name: str) -> str:
        if name.startswith("#"):
            return name
        return self.COLOR_MAP.get(name, "#333333")

    def _choose_custom_color(self) -> None:
        from tkinter import colorchooser
        color_code = colorchooser.askcolor(title="Escolher Cor do Texto", parent=self)
        if color_code and color_code[1]:
            hex_color = color_code[1]
            self.color_var.set(hex_color)

    def _add_text(self) -> None:
        text_content = self.text_var.get().strip() or "Texto Personalizado"
        font_size = self.font_size_var.get()
        color_name = self.color_var.get()
        hex_color = self._map_color_name_to_hex(color_name)

        text_id = self.canvas.create_text(
            150, 200,
            text=text_content,
            font=("Helvetica", font_size),
            fill=hex_color,
            anchor=tk.NW
        )
        self.elements[text_id] = {
            "type": "text",
            "content": text_content,
            "font_size": font_size,
            "color": hex_color
        }
        self.selected_item_id = text_id
        self._update_selection_indicator()

    def _paste_image(self, event: tk.Event | None = None) -> None:
        try:
            img = ImageGrab.grabclipboard()
        except Exception as exc:
            messagebox.showerror("Erro de clipboard", f"Não foi possível acessar a área de transferência: {exc}")
            return

        pil_img = None
        if isinstance(img, (list, tuple)):
            # Clipboard has copied file list
            for path_str in img:
                try:
                    path = Path(str(path_str))
                    if path.exists() and path.suffix.lower() in [".png", ".jpg", ".jpeg", ".webp", ".bmp"]:
                        pil_img = Image.open(path)
                        break
                except Exception:
                    pass
        elif isinstance(img, str):
            # Clipboard has single file path string
            try:
                path = Path(img)
                if path.exists() and path.suffix.lower() in [".png", ".jpg", ".jpeg", ".webp", ".bmp"]:
                    pil_img = Image.open(path)
            except Exception:
                pass
        elif isinstance(img, Image.Image):
            pil_img = img

        if pil_img is None:
            messagebox.showwarning(
                "Nenhuma imagem",
                "Nenhuma imagem ou arquivo de imagem encontrado na área de transferência.\n\n"
                "Copie uma imagem (Ctrl+C ou botão direito em imagem) antes de tentar colar."
            )
            return

        self._add_image_to_canvas(pil_img)

    def _import_image_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Selecionar Imagem para Importação",
            filetypes=[
                ("Imagens", "*.png;*.jpg;*.jpeg;*.webp;*.bmp"),
                ("Todos os arquivos", "*.*")
            ],
            parent=self
        )
        if path:
            try:
                pil_img = Image.open(path)
                self._add_image_to_canvas(pil_img)
            except Exception as exc:
                messagebox.showerror("Erro ao abrir imagem", f"Não foi possível carregar a imagem selecionada: {exc}")

    def _add_image_to_canvas(self, pil_img: Image.Image) -> None:
        # Initial scaling if too big
        max_w, max_h = 300, 300
        w, h = pil_img.size
        ratio = min(max_w / w, max_h / h)
        if ratio < 1.0:
            w = int(w * ratio)
            h = int(h * ratio)

        display_img = pil_img.resize((w, h), Image.Resampling.LANCZOS)
        photo_img = ImageTk.PhotoImage(display_img)

        # Place image near center/top
        img_id = self.canvas.create_image(
            150, 150,
            image=photo_img,
            anchor=tk.NW
        )

        self.elements[img_id] = {
            "type": "image",
            "content": pil_img, # Keep original PIL
            "display_img": display_img,
            "photo_img": photo_img,
            "width": w,
            "height": h
        }
        
        self.selected_item_id = img_id
        self._update_selection_indicator()

    def _resize_selected(self, factor: float) -> None:
        if not self.selected_item_id:
            return
        elem = self.elements.get(self.selected_item_id)
        if not elem:
            return

        if elem["type"] == "image":
            new_w = max(20, int(elem["width"] * factor))
            new_h = max(20, int(elem["height"] * factor))
            elem["width"] = new_w
            elem["height"] = new_h

            display_img = elem["content"].resize((new_w, new_h), Image.Resampling.LANCZOS)
            photo_img = ImageTk.PhotoImage(display_img)
            elem["display_img"] = display_img
            elem["photo_img"] = photo_img

            self.canvas.itemconfig(self.selected_item_id, image=photo_img)
            self._update_selection_indicator()

        elif elem["type"] == "text":
            new_size = max(6, int(elem["font_size"] * factor))
            elem["font_size"] = new_size
            self.canvas.itemconfig(
                self.selected_item_id,
                font=("Helvetica", new_size)
            )
            self._update_selection_indicator()
            # Sync size back to spinbox
            self._updating_sidebar = True
            self.font_size_var.set(new_size)
            self._updating_sidebar = False

    def _delete_selected(self, event: tk.Event | None = None) -> None:
        if self.selected_item_id:
            self.canvas.delete(self.selected_item_id)
            if self.selected_item_id in self.elements:
                del self.elements[self.selected_item_id]
            self.selected_item_id = None
            self._update_selection_indicator()

    def _clear_canvas(self) -> None:
        if messagebox.askyesno("Limpar Tudo", "Tem certeza de que deseja remover todos os elementos inseridos?"):
            for item_id in list(self.elements.keys()):
                self.canvas.delete(item_id)
            self.elements.clear()
            self.selected_item_id = None
            self._update_selection_indicator()

    def _generate_pdf(self) -> None:
        if not self.elements:
            messagebox.showwarning("Aviso", "Adicione pelo menos um texto ou imagem antes de gerar o PDF.")
            return

        elem_list = []
        for item_id, elem in self.elements.items():
            coords = self.canvas.coords(item_id)
            if not coords:
                continue
            x, y = coords[0], coords[1]

            if elem["type"] == "image":
                elem_list.append({
                    "type": "image",
                    "content": elem["content"],
                    "x": x,
                    "y": y,
                    "width": elem["width"],
                    "height": elem["height"]
                })
            elif elem["type"] == "text":
                elem_list.append({
                    "type": "text",
                    "content": elem["content"],
                    "x": x,
                    "y": y,
                    "font_size": elem["font_size"],
                    "color": elem.get("color", "#333333")
                })

        logo_path = self._resolve_logo_path()
        output_path = get_default_output_path()

        data = BannerData(elements=elem_list)

        try:
            generate_banner_pdf_fixed(data, output_path, logo_path)
        except Exception as exc:
            messagebox.showerror("Erro ao gerar PDF", f"Falha ao gerar o PDF: {exc}")
            return

        if messagebox.askyesno(
            "PDF Gerado",
            f"PDF gerado com sucesso em:\n{output_path}\n\nDeseja abrir a pasta Documentos?",
            parent=self
        ):
            os_startfile(output_path.parent)

    def _resolve_logo_path(self) -> Path:
        config_path = APP_DIR / "config.json"
        if config_path.exists():
            try:
                config = json.loads(config_path.read_text(encoding="utf-8"))
                logo_name = config.get("logo_filename", "logo_sysc.png")
                custom_logo = ASSETS_DIR / logo_name
                if custom_logo.exists():
                    return custom_logo
            except json.JSONDecodeError:
                pass
        return DEFAULT_LOGO


def os_startfile(path: Path) -> None:
    import os
    import subprocess

    if os.name == "nt":
        os.startfile(path)
    elif os.uname().sysname == "Darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def main() -> None:
    app = BannerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
