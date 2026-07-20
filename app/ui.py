"""Interface desktop para geração de banners SYSC."""

from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app.pdf_generator import BannerData, generate_banner_pdf_fixed, get_default_output_path

APP_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = APP_DIR / "assets"
DEFAULT_LOGO = ASSETS_DIR / "logo_sysc.png"


class BannerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("SYSC - Gerador de Banner A4")
        self.geometry("720x680")
        self.minsize(640, 620)
        self.configure(bg="#F4F6FA")

        self.imagem_produto_path = tk.StringVar()
        self._build_ui()

    def _build_ui(self) -> None:
        container = ttk.Frame(self, padding=20)
        container.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(
            container,
            text="Gerador de Apresentação de Produto",
            font=("Segoe UI", 16, "bold"),
        )
        title.pack(anchor=tk.W, pady=(0, 4))

        subtitle = ttk.Label(
            container,
            text="Preencha os campos e gere um banner A4 em PDF na pasta Documentos.",
            font=("Segoe UI", 10),
        )
        subtitle.pack(anchor=tk.W, pady=(0, 16))

        form = ttk.Frame(container)
        form.pack(fill=tk.BOTH, expand=True)
        form.columnconfigure(1, weight=1)

        self._add_entry(form, 0, "Cliente", "cliente")
        self._add_entry(form, 1, "Produto", "produto")

        ttk.Label(form, text="Resumo do produto").grid(row=2, column=0, sticky=tk.NW, pady=8)
        self.resumo = tk.Text(form, height=5, wrap=tk.WORD, font=("Segoe UI", 10))
        self.resumo.grid(row=2, column=1, sticky=tk.NSEW, pady=8)

        ttk.Label(form, text="Informações técnicas").grid(row=3, column=0, sticky=tk.NW, pady=8)
        self.informacoes = tk.Text(form, height=8, wrap=tk.WORD, font=("Segoe UI", 10))
        self.informacoes.grid(row=3, column=1, sticky=tk.NSEW, pady=8)

        form.rowconfigure(2, weight=1)
        form.rowconfigure(3, weight=2)

        image_frame = ttk.LabelFrame(container, text="Imagem do produto (opcional)", padding=12)
        image_frame.pack(fill=tk.X, pady=(12, 0))

        image_row = ttk.Frame(image_frame)
        image_row.pack(fill=tk.X)
        image_row.columnconfigure(0, weight=1)

        self.image_label = ttk.Label(image_row, text="Nenhuma imagem selecionada")
        self.image_label.grid(row=0, column=0, sticky=tk.W)

        ttk.Button(image_row, text="Selecionar imagem...", command=self._select_image).grid(
            row=0, column=1, padx=(8, 0)
        )
        ttk.Button(image_row, text="Remover", command=self._clear_image).grid(row=0, column=2, padx=(8, 0))

        actions = ttk.Frame(container)
        actions.pack(fill=tk.X, pady=(16, 0))

        ttk.Button(actions, text="Gerar PDF A4", command=self._generate_pdf).pack(side=tk.RIGHT)
        ttk.Button(actions, text="Limpar formulário", command=self._clear_form).pack(side=tk.RIGHT, padx=(0, 8))

        hint = ttk.Label(
            container,
            text=f"PDFs serão salvos em: {Path.home() / 'Documents'}",
            font=("Segoe UI", 9),
            foreground="#666666",
        )
        hint.pack(anchor=tk.W, pady=(12, 0))

    def _add_entry(self, parent: ttk.Frame, row: int, label: str, attr: str) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky=tk.W, pady=8)
        entry = ttk.Entry(parent, font=("Segoe UI", 10))
        entry.grid(row=row, column=1, sticky=tk.EW, pady=8)
        setattr(self, attr, entry)

    def _select_image(self) -> None:
        path = filedialog.askopenfilename(
            title="Selecionar imagem do produto",
            filetypes=[
                ("Imagens", "*.png;*.jpg;*.jpeg;*.webp;*.bmp"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if path:
            self.imagem_produto_path.set(path)
            self.image_label.config(text=Path(path).name)

    def _clear_image(self) -> None:
        self.imagem_produto_path.set("")
        self.image_label.config(text="Nenhuma imagem selecionada")

    def _clear_form(self) -> None:
        self.cliente.delete(0, tk.END)
        self.produto.delete(0, tk.END)
        self.resumo.delete("1.0", tk.END)
        self.informacoes.delete("1.0", tk.END)
        self._clear_image()

    def _generate_pdf(self) -> None:
        cliente = self.cliente.get().strip()
        produto = self.produto.get().strip()
        resumo = self.resumo.get("1.0", tk.END).strip()
        informacoes = self.informacoes.get("1.0", tk.END).strip()

        if not cliente:
            messagebox.showwarning("Campo obrigatório", "Informe o nome do cliente.")
            self.cliente.focus_set()
            return

        if not produto:
            messagebox.showwarning("Campo obrigatório", "Informe o nome do produto.")
            self.produto.focus_set()
            return

        logo_path = self._resolve_logo_path()
        output_path = get_default_output_path(cliente, produto)

        data = BannerData(
            cliente=cliente,
            produto=produto,
            resumo=resumo,
            informacoes_tecnicas=informacoes,
            imagem_produto=self.imagem_produto_path.get() or None,
        )

        try:
            generate_banner_pdf_fixed(data, output_path, logo_path)
        except Exception as exc:
            messagebox.showerror("Erro ao gerar PDF", str(exc))
            return

        if messagebox.askyesno(
            "PDF gerado",
            f"Banner salvo em:\n{output_path}\n\nDeseja abrir a pasta Documentos?",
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
        os.startfile(path)  # type: ignore[attr-defined]
    elif os.uname().sysname == "Darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def main() -> None:
    app = BannerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
