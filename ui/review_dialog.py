import io
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from urllib.parse import urlparse

import requests
from PIL import Image, ImageTk

from contacts_service import update_contact_photo
from image_search import QuotaExceededError, search_images_page

THUMB_SIZE = (150, 150)
PAGE_SIZE = 8
REQUEST_TIMEOUT = 10
HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; ContactsRUs/1.0)"}


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.replace("www.", "")
    except ValueError:
        return url


class ReviewDialog(tk.Toplevel):
    """Modal: search for a contact's photo, show candidates, let the user
    Approve one (uploads it), Skip, fetch more results, or edit the query.

    Each SerpApi call returns up to 100 image results for one query, so
    results are cached locally and "More results" only hits the network
    again once the cached batch of ~100 is exhausted."""

    def __init__(self, parent, service, api_key, quota, contact, on_done):
        super().__init__(parent)
        self.service = service
        self.api_key = api_key
        self.quota = quota
        self.contact = contact
        self.on_done = on_done
        self._cache = []
        self._serpapi_page = 0
        self._display_offset = 0
        self._photo_refs = []

        self.title(f"Find photo — {contact.display_name}")
        self.geometry("760x560")
        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._skip)

        self._build_widgets()
        self._run_search(reset=True)

    def _build_widgets(self):
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")

        ttk.Label(top, text="Search query:").pack(side="left")
        self.query_var = tk.StringVar(value=self._default_query())
        entry = ttk.Entry(top, textvariable=self.query_var, width=50)
        entry.pack(side="left", padx=6, fill="x", expand=True)
        entry.bind("<Return>", lambda e: self._run_search(reset=True))
        ttk.Button(top, text="Search", command=lambda: self._run_search(reset=True)).pack(side="left")

        self.status_var = tk.StringVar(value="Searching...")
        ttk.Label(self, textvariable=self.status_var, padding=(8, 0)).pack(fill="x")

        self.results_frame = ttk.Frame(self, padding=8)
        self.results_frame.pack(fill="both", expand=True)

        bottom = ttk.Frame(self, padding=8)
        bottom.pack(fill="x")
        self.previous_btn = ttk.Button(bottom, text="Previous results", command=self._previous_results, state="disabled")
        self.previous_btn.pack(side="left")
        ttk.Button(bottom, text="More results", command=self._more_results).pack(side="left", padx=(6, 0))
        ttk.Button(bottom, text="Skip this contact", command=self._skip).pack(side="right")

    def _default_query(self) -> str:
        if self.contact.organization:
            return f"{self.contact.display_name} {self.contact.organization}"
        return self.contact.display_name

    def _clear_results(self):
        for child in self.results_frame.winfo_children():
            child.destroy()
        self._photo_refs.clear()

    def _run_search(self, reset: bool):
        if reset:
            self._cache = []
            self._serpapi_page = 0
            self._display_offset = 0
            self._clear_results()
            self.status_var.set("Searching...")
        threading.Thread(target=self._fetch_worker, daemon=True).start()

    def _more_results(self):
        self._display_offset += PAGE_SIZE
        if self._display_offset < len(self._cache):
            self._display_from_cache()
            return
        self.status_var.set("Loading more results...")
        threading.Thread(target=self._fetch_worker, daemon=True).start()

    def _previous_results(self):
        if self._display_offset <= 0:
            return
        self._display_offset = max(0, self._display_offset - PAGE_SIZE)
        self._display_from_cache()

    def _fetch_worker(self):
        query = self.query_var.get().strip()
        try:
            results = search_images_page(self.api_key, query, self.quota, page=self._serpapi_page)
        except QuotaExceededError as e:
            message = str(e)
            self.after(0, lambda: self._show_error(message))
            return
        except Exception as e:
            message = f"Search failed: {e}"
            self.after(0, lambda: self._show_error(message))
            return
        self._serpapi_page += 1
        self._cache.extend(results)
        self.after(0, self._display_from_cache)

    def _show_error(self, message: str):
        self.status_var.set(message)
        messagebox.showerror("Search error", message, parent=self)

    def _display_from_cache(self):
        self._clear_results()
        self.previous_btn.configure(state="normal" if self._display_offset > 0 else "disabled")
        remaining = self.quota.remaining_this_month()
        window = self._cache[self._display_offset:self._display_offset + PAGE_SIZE]
        if not window:
            self.status_var.set(
                f"No matches found. Try editing the search above. ({remaining} searches left this month)"
            )
            return
        shown = f"{self._display_offset + 1}-{self._display_offset + len(window)}"
        self.status_var.set(
            f"Showing results {shown} — click Approve on a match. ({remaining} searches left this month)"
        )

        for i, result in enumerate(window):
            row, col = divmod(i, 4)
            cell = ttk.Frame(self.results_frame, padding=4)
            cell.grid(row=row, column=col)
            placeholder = ttk.Label(cell, text="loading...", width=18)
            placeholder.pack()
            ttk.Label(cell, text=_domain(result.source_page_url), wraplength=140).pack()
            approve_btn = ttk.Button(cell, text="Approve", state="disabled",
                                      command=lambda r=result: self._approve(r))
            approve_btn.pack(pady=(2, 0))
            threading.Thread(target=self._load_thumbnail, args=(result, placeholder, approve_btn), daemon=True).start()

    def _load_thumbnail(self, result, label_widget, button_widget):
        try:
            resp = requests.get(result.thumbnail_url, timeout=REQUEST_TIMEOUT, headers=HTTP_HEADERS)
            resp.raise_for_status()
            img = Image.open(io.BytesIO(resp.content))
            img.thumbnail(THUMB_SIZE)
            photo = ImageTk.PhotoImage(img)
        except Exception:
            self.after(0, lambda: label_widget.configure(text="(image failed\nto load)"))
            return
        self.after(0, lambda: self._apply_thumbnail(label_widget, button_widget, photo))

    def _apply_thumbnail(self, label_widget, button_widget, photo):
        self._photo_refs.append(photo)
        label_widget.configure(image=photo, text="")
        button_widget.configure(state="normal")

    def _approve(self, result):
        if not messagebox.askyesno(
            "Confirm",
            f"Set this as the contact photo for {self.contact.display_name}?",
            parent=self,
        ):
            return
        self.status_var.set("Uploading photo...")
        threading.Thread(target=self._approve_worker, args=(result,), daemon=True).start()

    def _approve_worker(self, result):
        try:
            resp = requests.get(result.full_image_url, timeout=REQUEST_TIMEOUT, headers=HTTP_HEADERS)
            resp.raise_for_status()
            img = Image.open(io.BytesIO(resp.content)).convert("RGB")
            img.thumbnail((512, 512))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=90)
            updated_contact = update_contact_photo(self.service, self.contact.resource_name, buf.getvalue())
        except Exception as e:
            message = f"Could not set photo: {e}"
            self.after(0, lambda: self._show_error(message))
            return
        self.after(0, lambda: self._finish(updated_contact))

    def _finish(self, updated_contact):
        self.on_done(updated_contact)
        self.destroy()

    def _skip(self):
        self.on_done(None)
        self.destroy()
