import os
import re
import time
import queue
import sqlite3
import logging
import threading
from datetime import datetime
from pathlib import Path
import shutil

import customtkinter as ctk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

COR_FUNDO = "#0b0f17"
COR_CARD = "#131923"
COR_BORDA = "#1d2432"
COR_SUPERFICIE = "#182030"
COR_AREA = "#0e131c"
COR_SEPARADOR = "#1b2231"
COR_ABA_INATIVA = "#1f2636"
COR_ABA_HOVER = "#293249"
COR_TEXTO = "#e6ebf5"
COR_TEXTO_SUAVE = "#8b95a9"
COR_PLACEHOLDER = "#5d687d"
VERDE = "#2fa56b"
VERDE_HOVER = "#268a58"
VERMELHO = "#b8404f"
VERMELHO_HOVER = "#9c3442"
RENOMEADO_ROTULO = "#4170dc"
RENOMEADO_NOME = "#7cc8ff"
TOAST_FUNDO = "#1d1a12"
TOAST_BORDA = "#4a3a1c"
TOAST_DESTAQUE = "#f5a33a"
TOAST_TEXTO = "#d5dbe8"
BADGE_FUNDO = "#153224"
BADGE_TEXTO = "#7fe3a6"
ESTADO_PARADO = {"fundo": "#1c1810", "rotulo": "#b98a3e", "status": "#f5a33a"}
ESTADO_ATIVO = {"fundo": "#13304d", "rotulo": "#6ea8d8", "status": "#7cc8ff"}

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

DB_NAME = "historico de monitoramento.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS historico (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            nome_original TEXT,
            nome_novo TEXT,
            acao TEXT,
            caminho_destino TEXT
        )
    ''')
    conn.commit()
    conn.close()

def registrar_no_banco(nome_orig, nome_novo, acao, destino):
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO historico (timestamp, nome_original, nome_novo, acao, caminho_destino)
            VALUES (?, ?, ?, ?, ?)
        ''', (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), nome_orig, nome_novo, acao, str(destino)))
        conn.commit()
        conn.close()
    except Exception as e:
        logging.error(f"Erro ao salvar no banco de dados: {e}")

class MonitorHandler(FileSystemEventHandler):
    def __init__(self, config, gui_callback=None):
        super().__init__()
        self.config = config
        self.gui_callback = gui_callback

    def processar_arquivo(self, caminho_arquivo: Path):
        if caminho_arquivo.suffix.lower() in ['.crdownload', '.part', '.tmp', '.aria2']:
            return
            
        if not caminho_arquivo.exists() or not caminho_arquivo.is_file():
            return

        tamanho_anterior = -1
        for _ in range(20): 
            try:
                if not caminho_arquivo.exists(): return
                tamanho_atual = caminho_arquivo.stat().st_size
                if tamanho_atual == tamanho_anterior and tamanho_atual > 0:
                    break
                tamanho_anterior = tamanho_atual
            except Exception:
                pass
            time.sleep(1.0) 

        nome_original = caminho_arquivo.name
        extensao = caminho_arquivo.suffix.lower()
        novo_nome = self.aplicar_regras_regex(nome_original)
        pasta_destino = self.determinar_destino(extensao)
        
        if pasta_destino:
            destino_final = pasta_destino / novo_nome
            
            if destino_final.exists():
                base = destino_final.stem
                ext = destino_final.suffix
                contador = 1
                while destino_final.exists():
                    destino_final = destino_final.with_name(f"{base}_({contador}){ext}")
                    contador += 1

            try:
                pasta_destino.mkdir(parents=True, exist_ok=True)
                shutil.move(str(caminho_arquivo), str(destino_final))
                
                nome_pasta = pasta_destino.name or str(pasta_destino)
                registrar_no_banco(nome_original, destino_final.name, nome_pasta, destino_final)
                
                if self.gui_callback:
                    self.gui_callback(f"[{datetime.now().strftime('%H:%M:%S')}] Organizado: {destino_final.name}")
            except Exception as e:
                logging.error(f"Erro ao processar {nome_original}: {e}")

    def on_created(self, event):
        if not event.is_directory:
            self.processar_arquivo(Path(event.src_path))

    def on_moved(self, event):
        if not event.is_directory:
            self.processar_arquivo(Path(event.dest_path))

    def aplicar_regras_regex(self, nome):
        nome_limpo = re.sub(r'[\s_]+', '_', nome)
        if self.config.get("adicionar_data"):
            data_prefixo = datetime.now().strftime('%Y%m%d')
            if not nome_limpo.startswith(data_prefixo):
                nome_limpo = f"{data_prefixo}_{nome_limpo}"
        return nome_limpo

    def determinar_destino(self, extensao):
        mapeamento = self.config.get("mapeamento_pastas", {})
        for ext_lista, pasta in mapeamento.items():
            if extensao in [e.strip().lower() for e in ext_lista.split(",")]:
                return Path(pasta)
        return Path(self.config.get("pasta_outros"))

class TriagemDeArquivosApp(ctk.CTk):
    ABAS = ("Monitoramento", "Diretórios", "Histórico / DB")
    CAMPOS = (
        ("origem", "Pasta Monitorada"),
        ("pdfs", "Destino PDFs/Docs"),
        ("imgs", "Destino Imagens"),
        ("outros", "Destino Geral"),
    )

    def __init__(self):
        super().__init__()
        self.title("Triagem de Arquivos")
        self.geometry("900x640")
        self.minsize(780, 560)
        self.configure(fg_color=COR_FUNDO)

        init_db()
        self.is_running = False
        self.fila_log = queue.Queue()
        self.linhas_log = []
        self.hist_scroll = None
        self.campos = {}
        self.toast = None
        self.toast_job = None
        self.data_prefixo_var = ctk.BooleanVar(value=True)

        self.criar_fontes()
        self.criar_layout()
        self.after(150, self.processar_fila_log)

    def criar_fontes(self):
        instaladas = set(tkfont.families(self))

        def escolher(candidatas, padrao):
            for nome in candidatas:
                if nome in instaladas:
                    return nome
            return padrao

        titulo = escolher(["Poppins"], "Segoe UI")
        texto = escolher(["Open Sans", "Segoe UI"], "Arial")
        mono = escolher(["Courier New", "Consolas", "DejaVu Sans Mono"], "Courier")

        self.f_titulo = ctk.CTkFont(family=titulo, size=28, weight="bold")
        self.f_status = ctk.CTkFont(family=titulo, size=20, weight="bold")
        self.f_aba = ctk.CTkFont(family=texto, size=13)
        self.f_aba_ativa = ctk.CTkFont(family=texto, size=13, weight="bold")
        self.f_botao = ctk.CTkFont(family=texto, size=13, weight="bold")
        self.f_texto = ctk.CTkFont(family=texto, size=13)
        self.f_rotulo = ctk.CTkFont(family=texto, size=11)
        self.f_cabecalho = ctk.CTkFont(family=texto, size=11, weight="bold")
        self.f_badge = ctk.CTkFont(family=texto, size=12, weight="bold")
        self.f_mono = ctk.CTkFont(family=mono, size=12)
        self.f_toast = ctk.CTkFont(family=texto, size=12)
        self.f_fechar = ctk.CTkFont(family=texto, size=18)

    def criar_layout(self):
        self.card = ctk.CTkFrame(self, fg_color=COR_CARD, corner_radius=16,
                                 border_width=1, border_color=COR_BORDA)
        self.card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(self.card, text="Triagem de Arquivos", font=self.f_titulo,
                     text_color="#ffffff").pack(pady=(18, 12))

        barra = ctk.CTkFrame(self.card, fg_color="transparent")
        barra.pack(fill="x", padx=20)
        self.botoes_abas = {}
        for i, nome in enumerate(self.ABAS):
            barra.grid_columnconfigure(i, weight=1, uniform="abas")
            btn = ctk.CTkButton(barra, text=nome, height=36, corner_radius=6,
                                command=lambda n=nome: self.mostrar_aba(n))
            btn.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0))
            self.botoes_abas[nome] = btn

        area = ctk.CTkFrame(self.card, fg_color="transparent")
        area.pack(fill="both", expand=True, padx=20, pady=(14, 18))
        self.paginas = {nome: ctk.CTkFrame(area, fg_color="transparent") for nome in self.ABAS}

        self.criar_aba_monitoramento(self.paginas["Monitoramento"])
        self.criar_aba_diretorios(self.paginas["Diretórios"])
        self.criar_aba_historico(self.paginas["Histórico / DB"])
        self.mostrar_aba("Monitoramento")

    def mostrar_aba(self, nome):
        for n, pagina in self.paginas.items():
            pagina.pack_forget()
            btn = self.botoes_abas[n]
            if n == nome:
                btn.configure(fg_color=VERDE, hover_color=VERDE_HOVER,
                              text_color="#ffffff", font=self.f_aba_ativa)
            else:
                btn.configure(fg_color=COR_ABA_INATIVA, hover_color=COR_ABA_HOVER,
                              text_color=COR_TEXTO_SUAVE, font=self.f_aba)
        self.paginas[nome].pack(fill="both", expand=True)
        if nome == "Histórico / DB":
            self.carregar_historico_db()

    def criar_aba_monitoramento(self, pagina):
        topo = ctk.CTkFrame(pagina, fg_color="transparent")
        topo.pack(fill="x")
        topo.grid_columnconfigure(0, weight=1, uniform="topo")
        topo.grid_columnconfigure(1, weight=1, uniform="topo")

        card_acao = ctk.CTkFrame(topo, fg_color=COR_SUPERFICIE, corner_radius=8)
        card_acao.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        ctk.CTkLabel(card_acao, text="Ação", font=self.f_rotulo,
                     text_color=COR_TEXTO_SUAVE).pack(anchor="w", padx=14, pady=(10, 0))
        self.btn_controlar = ctk.CTkButton(
            card_acao, text="Iniciar monitoramento", command=self.alternar_monitoramento,
            fg_color=VERDE, hover_color=VERDE_HOVER, height=34, corner_radius=6,
            font=self.f_botao, text_color="#ffffff")
        self.btn_controlar.pack(fill="x", padx=14, pady=(4, 14))

        self.card_estado = ctk.CTkFrame(topo, fg_color=ESTADO_PARADO["fundo"], corner_radius=8)
        self.card_estado.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        self.estado_rotulo = ctk.CTkLabel(self.card_estado, text="Estado", font=self.f_rotulo,
                                          text_color=ESTADO_PARADO["rotulo"])
        self.estado_rotulo.pack(anchor="w", padx=14, pady=(10, 0))
        self.status_label = ctk.CTkLabel(self.card_estado, text="Status: parado",
                                         font=self.f_status, text_color=ESTADO_PARADO["status"])
        self.status_label.pack(anchor="w", padx=14, pady=(0, 12))

        self.log_frame = ctk.CTkScrollableFrame(
            pagina, fg_color=COR_AREA, corner_radius=8,
            scrollbar_button_color=COR_SUPERFICIE, scrollbar_button_hover_color=COR_ABA_HOVER)
        self.log_frame.pack(fill="both", expand=True, pady=(14, 0))

    def criar_aba_diretorios(self, pagina):
        self.criar_seletor_pasta(pagina, "Pasta Monitorada:", "origem")
        self.criar_seletor_pasta(pagina, "Destino PDFs/Docs:", "pdfs")
        self.criar_seletor_pasta(pagina, "Destino Imagens:", "imgs")
        self.criar_seletor_pasta(pagina, "Destino Geral:", "outros")

        ctk.CTkCheckBox(
            pagina, text="Adicionar data no prefixo", variable=self.data_prefixo_var,
            font=self.f_texto, text_color=COR_TEXTO, fg_color=VERDE, hover_color=VERDE_HOVER,
            border_color=VERDE, checkmark_color="#ffffff", corner_radius=5,
            checkbox_width=22, checkbox_height=22
        ).pack(anchor="w", padx=6, pady=(10, 0))

    def criar_seletor_pasta(self, parent, label, chave):
        caixa = ctk.CTkFrame(parent, fg_color=COR_SUPERFICIE, corner_radius=8)
        caixa.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(caixa, text=label, font=self.f_rotulo,
                     text_color=COR_TEXTO_SUAVE).pack(anchor="w", padx=14, pady=(10, 4))

        linha = ctk.CTkFrame(caixa, fg_color="transparent")
        linha.pack(fill="x", padx=14, pady=(0, 12))
        linha.grid_columnconfigure(0, weight=1)

        campo = ctk.CTkEntry(
            linha, placeholder_text="Selecione uma pasta", height=36, corner_radius=6,
            border_width=0, fg_color=COR_AREA, text_color=COR_TEXTO,
            placeholder_text_color=COR_PLACEHOLDER, font=self.f_texto)
        campo.grid(row=0, column=0, sticky="ew")
        campo.bind("<Key>", lambda e: self.marcar_campo(chave, False))
        self.campos[chave] = campo

        ctk.CTkButton(
            linha, text="Procurar", width=140, height=30, corner_radius=6, font=self.f_botao,
            fg_color=VERDE, hover_color=VERDE_HOVER, text_color="#ffffff",
            command=lambda: self.escolher_pasta(chave)
        ).grid(row=0, column=1, padx=(14, 0))

    def escolher_pasta(self, chave):
        pasta = filedialog.askdirectory()
        if pasta:
            campo = self.campos[chave]
            campo.delete(0, "end")
            campo.insert(0, pasta)
            self.marcar_campo(chave, False)

    def valor_campo(self, chave):
        return self.campos[chave].get().strip()

    def criar_aba_historico(self, pagina):
        ctk.CTkButton(
            pagina, text="Atualizar histórico", command=self.carregar_historico_db,
            width=290, height=34, corner_radius=6, font=self.f_botao,
            fg_color=VERDE, hover_color=VERDE_HOVER, text_color="#ffffff"
        ).pack(pady=(0, 12))

        self.hist_area = ctk.CTkFrame(pagina, fg_color=COR_AREA, corner_radius=8)
        self.hist_area.pack(fill="both", expand=True)

    def criar_badge(self, parent, texto):
        badge = ctk.CTkFrame(parent, fg_color=BADGE_FUNDO, corner_radius=14)
        ctk.CTkLabel(badge, text=texto, font=self.f_badge, text_color=BADGE_TEXTO,
                     wraplength=180, justify="center").pack(padx=14, pady=4)
        return badge

    def carregar_historico_db(self):
        if self.hist_scroll is not None:
            self.hist_scroll.destroy()

        scroll = ctk.CTkScrollableFrame(
            self.hist_area, fg_color="transparent",
            scrollbar_button_color=COR_SUPERFICIE, scrollbar_button_hover_color=COR_ABA_HOVER)
        scroll.pack(fill="both", expand=True, padx=6, pady=6)
        scroll.grid_columnconfigure(0, minsize=190)
        scroll.grid_columnconfigure(1, weight=1)
        scroll.grid_columnconfigure(2, minsize=200)
        self.hist_scroll = scroll

        for col, titulo in enumerate(("Data e hora", "Arquivo", "Realocação")):
            ctk.CTkLabel(scroll, text=titulo, font=self.f_cabecalho, text_color=COR_TEXTO_SUAVE,
                         anchor="w").grid(row=0, column=col,
                                          sticky="w" if col < 2 else "",
                                          padx=(12 if col == 0 else 8, 8), pady=(8, 8))

        conn = sqlite3.connect(DB_NAME)
        registros = conn.cursor().execute(
            "SELECT timestamp, nome_original, nome_novo, acao FROM historico ORDER BY id DESC LIMIT 50"
        ).fetchall()
        conn.close()

        if not registros:
            ctk.CTkLabel(scroll, text="Nenhum arquivo organizado ainda.", font=self.f_texto,
                         text_color=COR_TEXTO_SUAVE).grid(row=1, column=0, columnspan=3, pady=30)
            return

        linha = 1
        for timestamp, original, novo, acao in registros:
            ctk.CTkFrame(scroll, height=5, corner_radius=0,
                         fg_color=COR_SEPARADOR).grid(row=linha, column=0, columnspan=3, sticky="ew")
            linha += 1
            ctk.CTkLabel(scroll, text=timestamp, font=self.f_mono, text_color="#c5cde0",
                         anchor="w").grid(row=linha, column=0, sticky="w", padx=(12, 8), pady=12)
            arquivo = ctk.CTkFrame(scroll, fg_color="transparent")
            arquivo.grid(row=linha, column=1, sticky="w", padx=8, pady=12)
            ctk.CTkLabel(arquivo, text=original, font=self.f_mono, text_color=COR_TEXTO,
                         anchor="w", justify="left", wraplength=380, height=0).pack(anchor="w")
            renomeado = ctk.CTkFrame(arquivo, fg_color="transparent")
            renomeado.pack(anchor="w")
            ctk.CTkLabel(renomeado, text="renomeado para", font=self.f_mono,
                         text_color=RENOMEADO_ROTULO, height=0).pack(side="left", padx=(0, 6))
            ctk.CTkLabel(renomeado, text=novo, font=self.f_mono, text_color=RENOMEADO_NOME,
                         anchor="w", justify="left", wraplength=300, height=0).pack(side="left")
            self.criar_badge(scroll, (acao or "").removeprefix("Movido para ")).grid(row=linha, column=2, padx=8, pady=12)
            linha += 1

    def enfileirar_log(self, texto):
        self.fila_log.put(texto)

    def processar_fila_log(self):
        try:
            while True:
                self.log_gui(self.fila_log.get_nowait())
        except queue.Empty:
            pass
        self.after(150, self.processar_fila_log)

    def log_gui(self, texto):
        linha = ctk.CTkFrame(self.log_frame, fg_color="transparent")
        linha.pack(fill="x", padx=12, pady=10)
        ctk.CTkFrame(linha, width=7, height=7, corner_radius=4,
                     fg_color=VERDE).pack(side="left", padx=(2, 12))
        ctk.CTkLabel(linha, text=texto, font=self.f_texto, text_color="#d5dbe8",
                     anchor="w", justify="left").pack(side="left", fill="x", expand=True)
        self.linhas_log.append(linha)

        while len(self.linhas_log) > 200:
            self.linhas_log.pop(0).destroy()

        self.update_idletasks()
        try:
            self.log_frame._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def marcar_campo(self, chave, erro):
        self.campos[chave].configure(border_width=1 if erro else 0, border_color=VERMELHO)

    def mostrar_notificacao(self, titulo, mensagem, duracao=4500):
        self.fechar_notificacao()

        toast = ctk.CTkFrame(self, fg_color=TOAST_FUNDO, corner_radius=10,
                             border_width=1, border_color=TOAST_BORDA)
        ctk.CTkFrame(toast, width=5, height=10, corner_radius=3,
                     fg_color=TOAST_DESTAQUE).pack(side="left", fill="y", padx=(10, 0), pady=10)

        corpo = ctk.CTkFrame(toast, fg_color="transparent")
        corpo.pack(side="left", fill="both", expand=True, padx=(12, 4), pady=10)
        ctk.CTkLabel(corpo, text=titulo, font=self.f_botao, text_color=TOAST_DESTAQUE,
                     anchor="w", height=0).pack(anchor="w")
        ctk.CTkLabel(corpo, text=mensagem, font=self.f_toast, text_color=TOAST_TEXTO,
                     anchor="w", justify="left", wraplength=270, height=0).pack(anchor="w", pady=(3, 0))

        ctk.CTkButton(toast, text="×", width=26, height=26, corner_radius=6, font=self.f_fechar,
                      fg_color="transparent", hover_color=COR_ABA_HOVER, text_color=COR_TEXTO_SUAVE,
                      command=self.fechar_notificacao).pack(side="right", anchor="n", padx=(0, 8), pady=8)

        toast.place(relx=1.0, x=-32, y=28, anchor="ne")
        toast.lift()
        self.toast = toast
        self.toast_job = self.after(duracao, self.fechar_notificacao)

    def fechar_notificacao(self):
        if self.toast_job is not None:
            self.after_cancel(self.toast_job)
            self.toast_job = None
        if self.toast is not None:
            self.toast.destroy()
            self.toast = None

    def validar_diretorios(self):
        faltando = [(chave, nome) for chave, nome in self.CAMPOS if not self.valor_campo(chave)]
        for chave, _ in self.CAMPOS:
            self.marcar_campo(chave, any(chave == f for f, _ in faltando))

        if faltando:
            self.mostrar_aba("Diretórios")
            plural = len(faltando) > 1
            self.mostrar_notificacao(
                "Diretórios não informados" if plural else "Diretório não informado",
                "Preencha o caminho de: " + ", ".join(nome for _, nome in faltando) + ".")
            return False

        origem = self.valor_campo("origem")
        if not Path(origem).is_dir():
            self.marcar_campo("origem", True)
            self.mostrar_aba("Diretórios")
            self.mostrar_notificacao("Pasta de origem não encontrada",
                                     f"O caminho \"{origem}\" não existe. Escolha uma pasta válida.")
            return False
        return True

    def atualizar_estado(self, rodando):
        if rodando:
            cores = ESTADO_ATIVO
            self.btn_controlar.configure(text="Parar monitoramento",
                                         fg_color=VERMELHO, hover_color=VERMELHO_HOVER)
            self.status_label.configure(text="Status: monitorando")
        else:
            cores = ESTADO_PARADO
            self.btn_controlar.configure(text="Iniciar monitoramento",
                                         fg_color=VERDE, hover_color=VERDE_HOVER)
            self.status_label.configure(text="Status: parado")
        self.card_estado.configure(fg_color=cores["fundo"])
        self.estado_rotulo.configure(text_color=cores["rotulo"])
        self.status_label.configure(text_color=cores["status"])

    def alternar_monitoramento(self):
        if not self.is_running:
            if not self.validar_diretorios():
                return
            config = {
                "pasta_outros": self.valor_campo("outros"),
                "adicionar_data": self.data_prefixo_var.get(),
                "mapeamento_pastas": {
                    ".pdf, .docx, .txt": self.valor_campo("pdfs"),
                    ".jpg, .jpeg, .png, .gif": self.valor_campo("imgs")
                }
            }
            origem = self.valor_campo("origem")
            self.handler = MonitorHandler(config, gui_callback=self.enfileirar_log)
            self.observer = Observer()
            self.observer.schedule(self.handler, path=origem, recursive=False)
            self.observer.start()
            
            for f in Path(origem).iterdir():
                if f.is_file(): self.handler.processar_arquivo(f)
            
            self.is_running = True
            self.atualizar_estado(True)
        else:
            self.observer.stop()
            self.is_running = False
            self.atualizar_estado(False)

if __name__ == "__main__":
    app = TriagemDeArquivosApp()
    app.mainloop()
