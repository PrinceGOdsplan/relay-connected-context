"""A small project picker for opening the local Relay dashboard."""
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
import webbrowser

from .cli import ensure_service, project_port
from .git_context import snapshot


def main():
    app = tk.Tk()
    app.title('Relay')
    app.geometry('520x270')
    app.resizable(False, False)
    app.configure(bg='#101a1e')
    tk.Label(app, text='relay.', bg='#101a1e', fg='#abedca', font=('Segoe UI', 27, 'bold')).pack(anchor='w', padx=30, pady=(24, 0))
    tk.Label(app, text='Shared context for your agents.', bg='#101a1e', fg='#c5d8d0', font=('Segoe UI', 11)).pack(anchor='w', padx=30)
    tk.Label(app, text='Choose a Git project to open its local workspace.', bg='#101a1e', fg='#9fb2b4', font=('Segoe UI', 10)).pack(anchor='w', padx=30, pady=(22, 12))

    def open_project():
        directory = filedialog.askdirectory(parent=app, title='Choose your Git project')
        if not directory:
            return
        try:
            repo = snapshot(directory)['repo_root']
            port = project_port(repo)
            ensure_service(repo, port)
            token = (Path(repo) / '.relay' / 'token').read_text(encoding='utf-8').strip()
            if not webbrowser.open(f'http://127.0.0.1:{port}/dashboard#token={token}'):
                raise RuntimeError('Could not open your browser')
            app.destroy()
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror('Could not open Relay', str(exc), parent=app)

    tk.Button(app, text='Choose project', command=open_project, bg='#abedca', fg='#092216', relief='flat', padx=18, pady=8, font=('Segoe UI', 11, 'bold')).pack(anchor='w', padx=30)
    app.mainloop()


if __name__ == '__main__':
    main()
