"""Interface desktop para geração de banners SYSC."""

from __future__ import annotations

import json
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk, simpledialog
import fitz  # PyMuPDF — PDF rendering
from PIL import Image, ImageTk, ImageGrab

from app.background_removal import remove_image_background
from app.pdf_generator import BannerData, generate_banner_pdf_fixed, get_default_output_path

APP_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = APP_DIR / "assets"
DEFAULT_LOGO = ASSETS_DIR / "logo_sysc.png"
BANNER_TEMPLATE = ASSETS_DIR / "banner_template.png"

# A4 canvas pixel dimensions (595 x 842 matches ReportLab points 1:1)
CANVAS_W = 595
CANVAS_H = 842

# Target slots corresponding to colored areas on the background template
BOXES = [
    # 1. Lilac: x=46..672, y=176..1044 (628x870 in 1414x2000 coordinates)
    {"x": 46 * 595 / 1414, "y": 176 * 842 / 2000, "w": 628 * 595 / 1414, "h": 870 * 842 / 2000},
    # 2. Blue: x=708..1364, y=188..528 (658x342 in 1414x2000 coordinates)
    {"x": 708 * 595 / 1414, "y": 188 * 842 / 2000, "w": 658 * 595 / 1414, "h": 342 * 842 / 2000},
    # 3. Orange: x=706..1362, y=572..1044 (658x474 in 1414x2000 coordinates)
    {"x": 706 * 595 / 1414, "y": 572 * 842 / 2000, "w": 658 * 595 / 1414, "h": 474 * 842 / 2000},
    # 4. Green: x=46..1364, y=1088..1856 (1320x770 in 1414x2000 coordinates)
    {"x": 46 * 595 / 1414, "y": 1088 * 842 / 2000, "w": 1320 * 595 / 1414, "h": 770 * 842 / 2000}
]

def fit_image_contain(pil_img: Image.Image, target_w: float, target_h: float) -> Image.Image:
    """Resize the PIL image to fit entirely within the target area (object-fit: contain).
    
    Preserves the original aspect ratio, never crops, never stretches.
    The result is a new RGBA image of exactly (target_w x target_h) pixels,
    with the resized image centered and the remaining area transparent.
    If the image is already smaller than the slot in both dimensions, it is
    not upscaled unnecessarily — it is placed at its original size, centered.
    """
    target_w = int(target_w)
    target_h = int(target_h)
    img_w, img_h = pil_img.size

    # Compute scale factor to fit inside the target box without upscaling
    scale = min(target_w / img_w, target_h / img_h, 1.0)  # 1.0 cap prevents upscaling
    new_w = max(1, int(img_w * scale))
    new_h = max(1, int(img_h * scale))

    # Only resize if needed
    if (new_w, new_h) != (img_w, img_h):
        resized = pil_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    else:
        resized = pil_img.copy()

    # Create a transparent canvas of the exact slot size
    canvas_img = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))

    # Center the resized image inside the transparent canvas
    offset_x = (target_w - new_w) // 2
    offset_y = (target_h - new_h) // 2

    # Ensure source is RGBA for compositing
    if resized.mode != "RGBA":
        resized = resized.convert("RGBA")

    canvas_img.paste(resized, (offset_x, offset_y), resized)
    return canvas_img

def fit_image_cover(pil_img: Image.Image, target_w: float, target_h: float) -> Image.Image:
    """Resize and crop the PIL image to cover the target area (object-fit: cover).
    
    Preserves original aspect ratio without deformation.
    Fills the entire target box (target_w x target_h), cropping excess proportionally
    and centered.
    Returns an RGBA PIL Image of exactly (target_w x target_h) pixels.
    """
    target_w = int(target_w)
    target_h = int(target_h)
    img_w, img_h = pil_img.size

    if img_w <= 0 or img_h <= 0:
        return Image.new("RGBA", (target_w, target_h), (255, 255, 255, 255))

    scale = max(target_w / img_w, target_h / img_h)
    new_w = max(1, int(round(img_w * scale)))
    new_h = max(1, int(round(img_h * scale)))

    resized = pil_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    right = left + target_w
    bottom = top + target_h

    cropped = resized.crop((left, top, right, bottom))
    if cropped.mode != "RGBA":
        cropped = cropped.convert("RGBA")
    return cropped

class BannerApp(tk.Tk):
    COLOR_MAP = {
        "Preto": "#000000",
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

        # Background image state
        self.bg_image_data = None          # lightened version shown on canvas / exported
        self._bg_image_original = None     # original full-quality image (kept for re-processing)
        self._custom_bg_canvas_id = None
        self._custom_bg_photo = None
        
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

        import_no_bg_btn = ttk.Button(
            btn_frame,
            text="Importar Imagem sem Fundo",
            command=self._import_image_without_background,
        )
        import_no_bg_btn.pack(fill=tk.X, pady=4)

        bg_img_btn = ttk.Button(btn_frame, text="Imagem de fundo", command=self._select_background_image)
        bg_img_btn.pack(fill=tk.X, pady=4)

        remove_bg_btn = ttk.Button(btn_frame, text="Remover Imagem de Fundo", command=self._remove_background_image)
        remove_bg_btn.pack(fill=tk.X, pady=4)

        clear_btn = ttk.Button(btn_frame, text="Limpar Tudo", command=self._clear_canvas)
        clear_btn.pack(fill=tk.X, pady=4)

        separator1 = tk.Frame(sidebar, height=1, bg="#E8E8E8")
        separator1.pack(fill=tk.X, padx=16, pady=12)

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
            "• Clique duplo no texto para editar seu conteúdo.\n\n"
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

        # Create default text fields replacing the purple/indigo rectangles
        self._create_default_text_fields()

    def _draw_canvas_background(self) -> None:
        """Draw the banner template image as the locked A4 background."""
        template_path = BANNER_TEMPLATE
        if not template_path.exists():
            # Fallback: plain white canvas
            return
        try:
            import numpy as np
            tmpl_img = Image.open(template_path).convert("RGBA")
            
            # Fix the incomplete phone underline in the template.
            # The phone text "+55 11 5589 9925" spans x≈1105..1384 but the
            # existing underline only reaches x≈1200. We extend it to match
            # the other two underlines which span the full text width.
            tmpl_data = np.array(tmpl_img)
            # Sample the underline colour from an existing pixel (y=1970, x=1150)
            underline_color = tmpl_data[1970, 1150].copy()
            # Draw the missing portion of the underline (rows 1970-1971,
            # matching the thickness of the SaoPaulo/contato underlines)
            for uy in (1970, 1971):
                for ux in range(1201, 1385):
                    tmpl_data[uy, ux] = underline_color
            tmpl_img = Image.fromarray(tmpl_data)

            tmpl_resized = tmpl_img.resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)

            # Convert near-white background pixels to transparent so custom background image shows through
            data = np.array(tmpl_resized)
            r, g, b, a = data[:, :, 0], data[:, :, 1], data[:, :, 2], data[:, :, 3]
            white_areas = (r > 240) & (g > 240) & (b > 240)
            data[:, :, 3][white_areas] = 0
            tmpl_transparent = Image.fromarray(data)

            self._bg_photo = ImageTk.PhotoImage(tmpl_transparent)
            self.canvas.create_image(
                0, 0,
                image=self._bg_photo,
                anchor=tk.NW,
                state=tk.DISABLED,
                tags="background"
            )
        except Exception as exc:
            print(f"[WARN] Falha ao carregar template: {exc}")

    def _bind_events(self) -> None:
        # Mouse Canvas bindings
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        
        # Keyboard bindings (global)
        self.bind("<Control-v>", self._paste_image)
        self.bind("<Control-V>", self._paste_image)
        self.bind("<Delete>", self._delete_selected)

    def _get_item_under_cursor(self, x: int, y: int) -> int | None:
        # Find all items overlapping a small box around the cursor
        clicked_items = self.canvas.find_overlapping(x - 1, y - 1, x + 1, y + 1)
        
        # Tkinter outputs items in stacking order (bottom to top).
        # We traverse in reverse to target the visually top-most clicked user element first.
        for item_id in reversed(clicked_items):
            tags = self.canvas.gettags(item_id)
            if "background" in tags or "indicator" in tags or "custom_background" in tags:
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
                    elem["content"] = new_text
                    display_text = new_text
                    if display_text == "" and elem.get("is_default_field"):
                        display_text = "Clique duplo para editar"
                    self.canvas.itemconfig(item_id, text=display_text)
                    self._update_selection_indicator()
                    
                    self._updating_sidebar = True
                    self.text_var.set(new_text)
                    self._updating_sidebar = False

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
            display_text = new_text
            if display_text == "" and elem.get("is_default_field"):
                display_text = "Clique duplo para editar"
            self.canvas.itemconfig(self.selected_item_id, text=display_text)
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
        text_content = simpledialog.askstring(
            "Adicionar Texto",
            "Digite o texto:",
            initialvalue="Texto Personalizado",
            parent=self
        )
        if text_content is None:
            return

        text_content = text_content.strip() or "Texto Personalizado"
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
        self._raise_all_texts_to_front()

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
                    suffix = path.suffix.lower()
                    if path.exists() and suffix in [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".pdf"]:
                        if suffix == ".pdf":
                            pil_img = self._load_pdf_as_image(path)
                        else:
                            pil_img = Image.open(path)
                        break
                except Exception:
                    pass
        elif isinstance(img, str):
            # Clipboard has single file path string
            try:
                path = Path(img)
                suffix = path.suffix.lower()
                if path.exists() and suffix in [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".pdf"]:
                    if suffix == ".pdf":
                        pil_img = self._load_pdf_as_image(path)
                    else:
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

    def _load_pdf_as_image(self, path: Path) -> Image.Image:
        """Render the first page of a PDF file as a PIL Image using PyMuPDF.

        Uses 150 DPI for a good balance between quality and memory usage.
        Returns an RGB PIL Image ready to be placed on the canvas.
        """
        doc = fitz.open(str(path))
        try:
            page = doc[0]  # Render only the first page
            # 72 pt/inch is the internal PDF unit; 150/72 ≈ 2.08× scale
            mat = fitz.Matrix(150 / 72, 150 / 72)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            pil_img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        finally:
            doc.close()
        return pil_img

    def _pick_import_file(self, title: str, filetypes: list[tuple[str, str]]) -> Path | None:
        path_str = filedialog.askopenfilename(title=title, filetypes=filetypes, parent=self)
        return Path(path_str) if path_str else None

    def _load_image_from_path(self, path: Path) -> Image.Image:
        if path.suffix.lower() == ".pdf":
            return self._load_pdf_as_image(path)
        return Image.open(path)

    def _import_image_file(self) -> None:
        path = self._pick_import_file(
            "Selecionar Imagem ou PDF para Importação",
            [
                ("Imagens e PDF", "*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.pdf"),
                ("Imagens", "*.png;*.jpg;*.jpeg;*.webp;*.bmp"),
                ("PDF", "*.pdf"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not path:
            return
        try:
            self._add_image_to_canvas(self._load_image_from_path(path))
        except Exception as exc:
            messagebox.showerror("Erro ao abrir arquivo", f"Não foi possível carregar o arquivo selecionado: {exc}")

    def _show_loading_indicator(self, message: str) -> tk.Toplevel:
        win = tk.Toplevel(self)
        win.title("")
        win.transient(self)
        win.resizable(False, False)
        win.grab_set()

        frame = ttk.Frame(win, padding=20)
        frame.pack()
        ttk.Label(frame, text=message, font=("Segoe UI", 10)).pack()

        win.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() // 2) - (win.winfo_width() // 2)
        y = self.winfo_rooty() + (self.winfo_height() // 2) - (win.winfo_height() // 2)
        win.geometry(f"+{x}+{y}")
        return win

    def _finish_background_import(
        self,
        pil_img: Image.Image | None,
        error: Exception | None,
        loading_win: tk.Toplevel,
    ) -> None:
        try:
            loading_win.grab_release()
            loading_win.destroy()
        except tk.TclError:
            pass

        if error is not None:
            messagebox.showerror(
                "Não foi possível remover o fundo",
                "Não conseguimos remover o fundo desta imagem.\n\n"
                "Tente outra imagem ou use \"Importar Imagem...\".",
                parent=self,
            )
            return

        if pil_img is not None:
            self._add_image_to_canvas(pil_img)

    def _import_image_without_background(self) -> None:
        path = self._pick_import_file(
            "Selecionar Imagem sem Fundo",
            [
                ("Imagens", "*.png;*.jpg;*.jpeg;*.webp"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not path:
            return

        loading = self._show_loading_indicator("Removendo fundo...")

        def worker() -> None:
            try:
                pil_img = self._load_image_from_path(path)
                result = remove_image_background(pil_img)
                self.after(0, lambda r=result: self._finish_background_import(r, None, loading))
            except Exception as exc:
                self.after(0, lambda e=exc: self._finish_background_import(None, e, loading))

        threading.Thread(target=worker, daemon=True).start()

    def _select_background_image(self) -> None:
        path_str = filedialog.askopenfilename(
            title="Selecionar Imagem de Fundo",
            filetypes=[
                ("Imagens e PDF", "*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.pdf"),
                ("Imagens", "*.png;*.jpg;*.jpeg;*.webp;*.bmp"),
                ("PDF", "*.pdf"),
                ("Todos os arquivos", "*.*")
            ],
            parent=self
        )
        if path_str:
            path = Path(path_str)
            try:
                if path.suffix.lower() == ".pdf":
                    pil_img = self._load_pdf_as_image(path)
                else:
                    pil_img = Image.open(path)

                # Fit to full A4 page (cover mode)
                cover_img = fit_image_cover(pil_img, CANVAS_W, CANVAS_H)
                self._bg_image_original = cover_img
                self.bg_image_data = self._lighten_background(cover_img)
                self._update_background_image_canvas()
            except Exception as exc:
                messagebox.showerror("Erro ao abrir imagem de fundo", f"Não foi possível carregar o arquivo selecionado: {exc}")

    def _remove_background_image(self) -> None:
        self.bg_image_data = None
        self._bg_image_original = None
        if self._custom_bg_canvas_id:
            self.canvas.delete(self._custom_bg_canvas_id)
            self._custom_bg_canvas_id = None
        self._custom_bg_photo = None

    @staticmethod
    def _lighten_background(img: Image.Image, opacity: float = 0.25) -> Image.Image:
        """Lighten a background image by blending it with white.

        Parameters
        ----------
        img : PIL.Image.Image
            The original RGBA background image at full resolution.
        opacity : float
            How much of the original image to keep (0.0 = fully white,
            1.0 = fully original).  Default 0.25 keeps the image subtle.

        Returns an RGBA image with the same dimensions and resolution.
        """
        img = img.convert("RGBA")
        # Create a white layer the same size
        white = Image.new("RGBA", img.size, (255, 255, 255, 255))
        # Blend: result = white * (1 - opacity) + img * opacity
        blended = Image.blend(white, img, opacity)
        return blended

    def _update_background_image_canvas(self) -> None:
        if self.bg_image_data is None:
            return

        self._custom_bg_photo = ImageTk.PhotoImage(self.bg_image_data)

        if self._custom_bg_canvas_id:
            self.canvas.itemconfig(self._custom_bg_canvas_id, image=self._custom_bg_photo)
        else:
            self._custom_bg_canvas_id = self.canvas.create_image(
                0, 0,
                image=self._custom_bg_photo,
                anchor=tk.NW,
                state=tk.DISABLED,
                tags="custom_background"
            )
        # Ensure it is at the very bottom of the canvas stacking order
        self.canvas.tag_lower(self._custom_bg_canvas_id)

    def _add_image_to_canvas(self, pil_img: Image.Image) -> None:
        # Find next slot based on current number of images
        current_images = [eid for eid, el in self.elements.items() if el["type"] == "image"]
        idx = len(current_images) % 4
        box = BOXES[idx]

        # Slot dimensions in canvas pixels
        w, h = int(box["w"]), int(box["h"])

        # Fit the image proportionally inside the slot (object-fit: contain).
        # The returned image is exactly (w x h) RGBA with transparent padding.
        fitted_img = fit_image_contain(pil_img, w, h)

        photo_img = ImageTk.PhotoImage(fitted_img)

        # Place image exactly inside the slot coordinates
        img_id = self.canvas.create_image(
            int(box["x"]), int(box["y"]),
            image=photo_img,
            anchor=tk.NW
        )

        self.elements[img_id] = {
            "type": "image",
            "content": fitted_img,  # RGBA image with contain layout (used by PDF generator)
            "display_img": fitted_img,
            "photo_img": photo_img,
            "width": w,
            "height": h
        }

        self.selected_item_id = img_id
        self._update_selection_indicator()
        self._raise_all_texts_to_front()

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
            self._create_default_text_fields()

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
                if elem.get("is_default_field") and elem["content"] == "":
                    continue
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

        # Sort elements so that all images are placed first, and all texts are placed after them
        # (This ensures that texts are drawn on top of images in the PDF)
        images = [e for e in elem_list if e["type"] == "image"]
        texts = [e for e in elem_list if e["type"] == "text"]
        data = BannerData(elements=images + texts, background_image=self.bg_image_data)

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

    def _create_default_text_fields(self) -> None:
        """Create default text fields replacing the purple/indigo rectangles."""
        default_fields = [
            {"x": 335.8, "y": 89.2},
            {"x": 335.8, "y": 250.9},
            {"x": 40.4, "y": 476.6}
        ]
        
        for f in default_fields:
            text_id = self.canvas.create_text(
                int(f["x"]), int(f["y"]),
                text="Clique duplo para editar",
                font=("Helvetica", 14),
                fill="#000000",
                anchor=tk.NW
            )
            self.elements[text_id] = {
                "type": "text",
                "content": "",
                "is_default_field": True,
                "font_size": 14,
                "color": "#000000"
            }

    def _raise_all_texts_to_front(self) -> None:
        """Bring all text elements on the canvas to the front."""
        for item_id, elem in list(self.elements.items()):
            if elem["type"] == "text":
                self.canvas.tag_raise(item_id)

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
