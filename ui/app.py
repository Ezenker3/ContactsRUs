import io
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import requests
from PIL import Image, ImageTk

import config
import contacts_service
import google_auth
from image_search import QuotaTracker
from ui.review_dialog import ReviewDialog

PREVIEW_SIZE = (180, 180)
HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; ContactsRUs/1.0)"}


class SetupFrame(ttk.Frame):
    """First-run form to collect the SerpApi key and the OAuth credentials.json
    path, then hand off to on_submit."""

    def __init__(self, parent, on_submit):
        super().__init__(parent, padding=24)
        self.on_submit = on_submit

        ttk.Label(
            self,
            text="First-time setup",
            font=("", 14, "bold"),
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 12))

        ttk.Label(
            self,
            text=(
                "You need a Google Cloud OAuth Desktop client (credentials.json) for\n"
                "reading/writing your contacts, and a SerpApi key (serpapi.com) for\n"
                "image search — SerpApi's free tier includes 100 searches/month."
            ),
            justify="left",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 16))

        ttk.Label(self, text="SerpApi key:").grid(row=2, column=0, sticky="w")
        self.api_key_var = tk.StringVar()
        ttk.Entry(self, textvariable=self.api_key_var, width=50).grid(row=2, column=1, columnspan=2, sticky="we", pady=4)

        ttk.Label(self, text="credentials.json path:").grid(row=3, column=0, sticky="w")
        self.creds_var = tk.StringVar(value="credentials.json")
        ttk.Entry(self, textvariable=self.creds_var, width=40).grid(row=3, column=1, sticky="we", pady=4)
        ttk.Button(self, text="Browse...", command=self._browse).grid(row=3, column=2, padx=(6, 0))

        ttk.Button(self, text="Save and continue", command=self._submit).grid(
            row=4, column=0, columnspan=3, pady=(16, 0)
        )

        self.columnconfigure(1, weight=1)

    def _browse(self):
        path = filedialog.askopenfilename(
            title="Select credentials.json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if path:
            self.creds_var.set(path)

    def _submit(self):
        api_key = self.api_key_var.get().strip()
        creds_path = self.creds_var.get().strip()
        if not api_key or not creds_path:
            messagebox.showerror("Missing info", "Please fill in both fields.", parent=self)
            return
        self.on_submit(api_key, creds_path)


class ContactsApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ContactsRUs — Google Contacts Photo Finder")
        self.geometry("950x620")

        self.service = None
        self.api_key = None
        self.credentials_path = None
        self.quota = None
        self.contacts = []
        self.iid_to_contact = {}
        self.selected_contact = None
        self.missing_queue = []
        self._preview_photo_ref = None

        if config.config_exists():
            try:
                cfg = config.load_config()
                self._start_with_config(cfg)
                return
            except ValueError:
                pass
        self._show_setup()

    # ---- setup ----

    def _show_setup(self):
        self.setup_frame = SetupFrame(self, on_submit=self._on_setup_submit)
        self.setup_frame.pack(fill="both", expand=True)

    def _on_setup_submit(self, api_key, credentials_path):
        cfg = config.save_config(api_key, credentials_path)
        self.setup_frame.destroy()
        self._start_with_config(cfg)

    def _start_with_config(self, cfg):
        self.api_key = cfg["api_key"]
        self.credentials_path = cfg["credentials_path"]
        self.quota = QuotaTracker()
        self._build_main_ui()
        self._authenticate_and_load()

    # ---- main UI ----

    def _build_main_ui(self):
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Filter:").pack(side="left")
        self.filter_var = tk.StringVar()
        self.filter_var.trace_add("write", lambda *_: self._refresh_tree())
        ttk.Entry(top, textvariable=self.filter_var, width=30).pack(side="left", padx=6)
        self.quota_var = tk.StringVar(value="")
        ttk.Label(top, textvariable=self.quota_var).pack(side="right")

        body = ttk.Frame(self, padding=(8, 0, 8, 8))
        body.pack(fill="both", expand=True)

        columns = ("organization", "photo")
        self.tree = ttk.Treeview(body, columns=columns, show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Name")
        self.tree.heading("organization", text="Organization")
        self.tree.heading("photo", text="Photo")
        self.tree.column("#0", width=260)
        self.tree.column("organization", width=220)
        self.tree.column("photo", width=90, anchor="center")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side="left", fill="y")
        self.tree.configure(yscrollcommand=scrollbar.set)

        preview = ttk.Frame(body, padding=(16, 0, 0, 0), width=260)
        preview.pack(side="left", fill="y")
        preview.pack_propagate(False)

        self.preview_image_label = ttk.Label(preview, text="Select a contact", anchor="center")
        self.preview_image_label.pack(pady=(0, 8))
        self.preview_name_var = tk.StringVar()
        ttk.Label(preview, textvariable=self.preview_name_var, font=("", 11, "bold")).pack()
        self.preview_org_var = tk.StringVar()
        ttk.Label(preview, textvariable=self.preview_org_var).pack(pady=(0, 12))
        self.find_photo_btn = ttk.Button(preview, text="Find photo...", command=self._find_photo_selected, state="disabled")
        self.find_photo_btn.pack(fill="x")
        ttk.Button(preview, text="Find photos for all missing", command=self._start_batch).pack(fill="x", pady=(8, 0))

        self.status_var = tk.StringVar(value="Loading contacts...")
        ttk.Label(self, textvariable=self.status_var, padding=8).pack(fill="x")

    # ---- auth + load ----

    def _authenticate_and_load(self):
        self.status_var.set("Signing in to Google (check your browser)...")
        threading.Thread(target=self._auth_worker, daemon=True).start()

    def _auth_worker(self):
        try:
            service = google_auth.get_people_service(self.credentials_path)
            contacts = contacts_service.list_contacts(service)
        except Exception as e:
            message = str(e)
            self.after(0, lambda: self._show_fatal_error(message))
            return
        self.service = service
        self.after(0, lambda: self._populate_contacts(contacts))

    def _show_fatal_error(self, message):
        self.status_var.set("Failed to load contacts.")
        messagebox.showerror("Error", message, parent=self)

    def _populate_contacts(self, contacts):
        self.contacts = contacts
        self._refresh_tree()
        self._update_quota_label()
        self.status_var.set(f"Loaded {len(contacts)} contacts.")

    def _update_quota_label(self):
        self.quota_var.set(f"SerpApi searches left this month: {self.quota.remaining_this_month()}")

    # ---- tree ----

    def _refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        self.iid_to_contact.clear()
        needle = self.filter_var.get().strip().lower()
        for contact in self.contacts:
            if needle and needle not in contact.display_name.lower():
                continue
            iid = contact.resource_name
            self.tree.insert(
                "",
                "end",
                iid=iid,
                text=contact.display_name,
                values=(contact.organization or "", "Yes" if contact.has_photo else "No"),
            )
            self.iid_to_contact[iid] = contact

    def _on_select(self, _event):
        selection = self.tree.selection()
        if not selection:
            return
        contact = self.iid_to_contact.get(selection[0])
        if not contact:
            return
        self.selected_contact = contact
        self.preview_name_var.set(contact.display_name)
        self.preview_org_var.set(contact.organization or "")
        self.find_photo_btn.configure(state="normal")
        self.preview_image_label.configure(image="", text="(no photo)" if not contact.has_photo else "Loading...")
        if contact.photo_url:
            threading.Thread(target=self._load_preview_photo, args=(contact,), daemon=True).start()

    def _load_preview_photo(self, contact):
        try:
            resp = requests.get(contact.photo_url, timeout=10, headers=HTTP_HEADERS)
            resp.raise_for_status()
            img = Image.open(io.BytesIO(resp.content))
            img.thumbnail(PREVIEW_SIZE)
            photo = ImageTk.PhotoImage(img)
        except Exception:
            self.after(0, lambda: self.preview_image_label.configure(text="(preview failed)"))
            return
        if self.selected_contact is not contact:
            return
        self.after(0, lambda: self._apply_preview_photo(photo))

    def _apply_preview_photo(self, photo):
        self._preview_photo_ref = photo
        self.preview_image_label.configure(image=photo, text="")

    # ---- photo search ----

    def _find_photo_selected(self):
        if self.selected_contact:
            self._open_review_dialog(self.selected_contact, on_done=None)

    def _open_review_dialog(self, contact, on_done):
        def done(updated_contact):
            if updated_contact:
                self._replace_contact(updated_contact)
            if on_done:
                self.after(0, lambda: on_done(updated_contact))
            self._update_quota_label()

        ReviewDialog(self, self.service, self.api_key, self.quota, contact, done)

    def _replace_contact(self, updated_contact):
        for i, c in enumerate(self.contacts):
            if c.resource_name == updated_contact.resource_name:
                self.contacts[i] = updated_contact
                break
        if self.selected_contact and self.selected_contact.resource_name == updated_contact.resource_name:
            self.selected_contact = updated_contact
        self._refresh_tree()

    # ---- batch mode ----

    def _start_batch(self):
        self.missing_queue = [c for c in self.contacts if not c.has_photo]
        if not self.missing_queue:
            messagebox.showinfo("Nothing to do", "Every contact already has a photo.", parent=self)
            return
        self._process_next_in_batch()

    def _process_next_in_batch(self):
        if not self.missing_queue:
            messagebox.showinfo("Done", "Finished going through contacts missing a photo.", parent=self)
            return
        contact = self.missing_queue.pop(0)
        self._open_review_dialog(contact, on_done=lambda _result: self._process_next_in_batch())
