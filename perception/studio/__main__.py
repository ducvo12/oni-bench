"""Launch with python3 -m perception.studio [Scene_directory]."""
import json
import sys
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .capture import Capture, RATINGS, demo
from .trials import MODES, POINT, RUNS, run_trial, save

INK, SLATE, PAPER, MINT, NAVY = "#162933", "#536570", "#f1f5f5", "#8ee5c2", "#10222c"
WIDTH = 344


def label(parent, text="", *, size=13, bold=False, color=INK, **kw):
    return tk.Label(parent, text=text, font=("Helvetica", -size-1, "bold" if bold else "normal"),
                    bg=parent["bg"], fg=color, anchor="w", justify="left", **kw)


def button(parent, text, action, primary=False):
    return ttk.Button(parent, text=text, command=action, style="Go.TButton" if primary else "TButton")


class Studio:
    def __init__(self, root):
        self.root = root
        root.title("ONI Bench   /   Perception studio")
        root.geometry("1180x770")
        root.minsize(990, 720)
        root.configure(bg=PAPER)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", font=("Helvetica", -14))
        style.configure("TButton", foreground=INK, background="white", padding=(9, 6),
                        bordercolor="#ccdadb", width=0)
        style.configure("Go.TButton", foreground=NAVY, background=MINT, bordercolor=MINT,
                        font=("Helvetica", -14, "bold"))
        style.map("TButton", background=[("active", "#cfefe1")])
        style.configure("TCheckbutton", background="white", foreground=INK)
        style.configure("TRadiobutton", background="white", foreground=INK)
        style.configure("Treeview", rowheight=30)
        style.configure("TNotebook.Tab", padding=(18, 8))
        head = tk.Frame(root, bg=NAVY, padx=20, pady=13)
        head.pack(fill="x")
        label(head, "ONI  /  PERCEPTION", color=MINT, size=15, bold=True).pack(side="left")
        label(head, "    PRIVATE    ·    OFFLINE", color="#b6c9d0", size=11).pack(side="left")
        button(head, "Open scene folder…", self.choose, True).pack(side="right")
        button(head, "Synthetic example", self.example).pack(side="right", padx=10)
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=15, pady=14)
        self.body = tk.Frame(self.tabs, bg=PAPER)
        self.results = tk.Frame(self.tabs, bg="white", padx=24, pady=18)
        self.tabs.add(self.body, text="01    Scene review")
        self.tabs.add(self.results, text="02    Trial comparison", state="disabled")
        self.view = tk.StringVar(value="A")
        self.grid, self.full = tk.BooleanVar(), tk.BooleanVar()
        self.aligned, self.clean = tk.BooleanVar(), tk.BooleanVar()
        self.rating = tk.StringVar()
        self.limit, self.repeats = tk.StringVar(value="4"), tk.StringVar(value="1")
        self.mode = tk.StringVar(value=MODES[0])
        self.board()
        self.controls()
        self.temp = TemporaryDirectory()
        demo(self.temp.name)
        self.example()

    def board(self):
        left = tk.Frame(self.body, bg=PAPER)
        left.pack(side="left", expand=True, fill="both", padx=(0, 12))
        self.title = label(left, size=15, bold=True)
        self.title.pack(fill="x", pady=(10, 4))
        self.info = label(left, color=SLATE, size=12, wraplength=580)
        self.info.pack(fill="x", pady=(0, 8))
        bar = tk.Frame(left, bg="white", padx=7, pady=8)
        bar.pack(fill="x")
        for a, name in zip("ABC", ("Native", "Filtered", "Text")):
            ttk.Radiobutton(bar, text=f"{a}   {name}", variable=self.view, value=a,
                            command=self.render).pack(side="left", padx=6)
        for text, var in (("1:1", self.full), ("Grid", self.grid)):
            ttk.Checkbutton(bar, text=text, variable=var, command=self.render).pack(side="right", padx=5)
        holder = tk.Frame(left, bg=NAVY)
        holder.pack(fill="both", expand=True)
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.canvas = c = tk.Canvas(holder, bg=NAVY, highlightthickness=0, width=50, height=50)
        c.grid(sticky="nsew")
        for axis, row, col in [("x", 1, 0), ("y", 0, 1)]:
            sb = ttk.Scrollbar(holder, orient="horizontal" if col == 0 else "vertical",
                               command=getattr(c, axis+"view"))
            c.configure(**{axis+"scrollcommand": sb.set})
            sb.grid(row=row, column=col, sticky="nsew")
        c.bind("<Configure>", self.render)
        c.bind("<Button-1>", self.inspect)
        c.bind("<space>", self.blink)
        self.tile = label(left, size=13, bold=True, wraplength=570)
        self.tile.pack(fill="x", pady=(8, 2))
        self.reading = label(left, size=12, color=SLATE, wraplength=570)
        self.reading.pack(fill="x")
        label(left, "Click a tile to inspect. With the board focused, press Space to switch A / B.",
              size=12, color=SLATE).pack(fill="x", pady=6)

    def controls(self):
        panel = tk.Frame(self.body, bg="white", width=WIDTH)
        panel.pack(side="right", fill="y")
        panel.pack_propagate(False)
        side = tk.Frame(panel, bg="white", padx=15, pady=12)
        side.pack(fill="both", expand=True)
        label(side, "Alignment", size=16, bold=True).pack(anchor="w")
        for var, prompt in [(self.aligned, "Same pause, grid and three landmarks"),
                            (self.clean, "Fog matches, no HUD or private labels")]:
            ttk.Checkbutton(side, text=prompt, variable=var).pack(anchor="w", pady=3)
        ttk.Separator(side).pack(fill="x", pady=7)
        row = tk.Frame(side, bg="white")
        row.pack(fill="x", pady=(0, 4))
        self.review_label = label(row, size=15, bold=True)
        self.review_label.pack(side="left")
        button(row, "Locate", lambda: self.select(self.selector.current())).pack(side="right")
        self.selector = ttk.Combobox(side, state="readonly")
        self.selector.pack(fill="x")
        self.selector.bind("<<ComboboxSelected>>", lambda event: self.select(self.selector.current()))
        self.prompt = label(side, wraplength=305, height=4)
        self.prompt.pack(fill="x")
        self.key = tk.StringVar()
        ttk.Entry(side, textvariable=self.key, state="readonly", foreground="#146851").pack(fill="x", pady=(0, 6))
        group = tk.Frame(side, bg="white")
        group.pack(fill="x")
        for i, name in enumerate(RATINGS):
            ttk.Radiobutton(group, variable=self.rating, value=name, text=name,
                            command=self.rate).grid(row=i//3, column=i%3, sticky="w", padx=(0, 9), pady=3)
        label(side, "Only Both enters the trial. Check each answer against both images first.",
              wraplength=305, size=12, color=SLATE).pack(fill="x", pady=5)
        ttk.Separator(side).pack(fill="x", pady=8)
        label(side, "Mock trial   /   A – E", bold=True, size=15).pack(fill="x")
        for title, var, values in [("Script", self.mode, MODES), ("Tool limit", self.limit, list(range(13))),
                                   ("Repeats", self.repeats, list(range(1, 6)))]:
            line = tk.Frame(side, bg="white")
            line.pack(fill="x", pady=3)
            label(line, title).pack(side="left")
            ttk.Combobox(line, textvariable=var, state="readonly", values=values, width=17).pack(side="right")
        button(side, "Run five arms  →", self.launch, True).pack(fill="x", pady=(9, 4))
        self.plan = label(side, color=SLATE, size=12)
        self.plan.pack(fill="x")
        self.repeats.trace_add("write", lambda *_: self.count())

    def choose(self):
        path = filedialog.askdirectory(title="Select a complete Scene_ folder", mustexist=True)
        if path:
            self.load(path)

    def example(self):
        self.load(self.temp.name)

    def load(self, path):
        try:
            cap = Capture(path)
            photos = [tk.PhotoImage(data=b, format="png") for b in cap.images]
        except Exception as exc:
            messagebox.showerror("Scene rejected", f"{exc}\n\nCurrent scene unchanged. Select the complete folder.")
            return
        self.cap, self.photos = cap, photos
        self.aligned.set(False)
        self.clean.set(False)
        self.view.set("A")
        self.full.set(False)
        self.results_clear()
        self.tabs.select(0)
        self.tabs.tab(1, state="disabled")
        title = "Synthetic example" if cap.synthetic else f"Cycle {cap.cycle}    /    {cap.scene_id[:8]}"
        self.title.config(text=f"{title}     ·     {cap.w} × {cap.h}     ·     {cap.pitch} px / tile")
        note = "8 hashes checked   ·   Snapshot, tools and masks agree"
        if not cap.synthetic:
            stats = cap.stats
            pw = stats["nativeRectBottomLeft"][2]
            note += f"    ·    Native {pw/cap.w:.1f} px / tile    ·    Frames {stats['nativeFrame']} → {stats['filteredFrame']}"
        if cap.warnings:
            note += "   /   Review " + ", ".join(cap.warnings)
        self.info.config(text=note, fg="#994400" if cap.warnings else SLATE)
        self.selector["values"] = [f"{i+1:02}    {q['id'].title()}    {POINT.search(q['question'])[0]}"
                                   for i, q in enumerate(cap.questions)]
        self.select(0)

    def count(self):
        n = list(self.cap.ratings.values()).count("Both")
        self.plan.config(text=f"{n} approved    ·    {n*5*int(self.repeats.get())} isolated sessions")

    def rate(self):
        self.cap.ratings[self.question["id"]] = self.rating.get()
        self.count()

    def select(self, i):
        self.selector.current(i)
        self.question = q = self.cap.questions[i]
        self.review_label.config(text=f"Private key     {i+1} / {len(self.cap.questions)}")
        self.prompt.config(text=q["question"])
        self.key.set("Expected    " + q["answer"])
        self.rating.set(self.cap.ratings[q["id"]])
        self.count()
        self.point = tuple(map(int, POINT.search(q["question"]).groups()))
        self.render()
        if self.view.get() != "C":
            c = self.canvas
            for axis, p, n in zip("xy", self.point, (self.cap.w, self.cap.h)):
                lo, hi = getattr(c, axis+"view")()
                getattr(c, axis+"view_moveto")((p+.5)/n - (hi-lo)/2)

    def blink(self, event):
        self.view.set("B" if self.view.get() == "A" else "A")
        self.render()
        return "break"

    def inspect(self, event):
        c = self.canvas
        c.focus_set()
        if self.view.get() == "C":
            return
        x = int((c.canvasx(event.x)-self.x0)//self.scale)
        y = int((c.canvasy(event.y)-self.y0)//self.scale)
        if 0 <= x < self.cap.w and 0 <= y < self.cap.h:
            self.point = x, y
            self.render()

    def render(self, event=None):
        if not hasattr(self, "cap"):
            return
        cap, c = self.cap, self.canvas
        c.delete("all")
        w, h = max(1, c.winfo_width()), max(1, c.winfo_height())
        x, y = self.point
        if self.view.get() == "C":
            parts = [json.dumps(cap.compact["legend"], ensure_ascii=False), *cap.compact["rows"], "",
                     *(json.dumps(g, ensure_ascii=False) for g in cap.compact["objects"])]
            c.create_text(15, 15, text="\n".join(parts), anchor="nw", font=("Menlo", -14), fill=MINT)
            c.config(scrollregion=c.bbox("all"))
            c.xview_moveto(0)
            c.yview_moveto(0)
        else:
            photo = self.photos[self.view.get() == "B"]
            factor = 1 if self.full.get() or w < 10 else max(1, -(-photo.width()//w), -(-photo.height()//h))
            self.shown = photo if factor == 1 else photo.subsample(factor)
            self.scale = s = cap.pitch/factor
            self.x0, self.y0 = u, v = max(0,(w-self.shown.width())//2), max(0,(h-self.shown.height())//2)
            c.config(scrollregion=(0, 0, max(w,self.shown.width()), max(h,self.shown.height())))
            c.create_image(u,v,image=self.shown,anchor="nw")
            if self.grid.get():
                for i in range(1,cap.w):
                    c.create_line(u+i*s,v,u+i*s,v+cap.h*s,fill="#43606a")
                for i in range(1,cap.h):
                    c.create_line(u,v+i*s,u+cap.w*s,v+i*s,fill="#43606a")
            c.create_rectangle(u+x*s, v+y*s, u+(x+1)*s, v+(y+1)*s, outline="white", width=2)
        tile = cap.scene.call("inspect_tile", dict(x=x,y=y))
        self.tile.config(text=f"({x}, {y})    {tile['cell'].get('reading','Unknown / fog')[:100]}")
        names = [e["kind"] + " · " + e["id"] for e in tile["entities"]]
        detail = "     ".join(names) if names else "No reported occupants. Absence is unverified."
        if len(detail) > 140:
            detail = f"{len(names)} records   ·   " + detail[:120] + "…"
        self.reading.config(text=detail)

    def launch(self):
        try:
            self.cap.aligned, self.cap.clean = self.aligned.get(), self.clean.get()
            report = run_trial(self.cap, int(self.limit.get()), int(self.repeats.get()), self.mode.get())
            folder = save(report, RUNS)
        except (OSError, ValueError) as e:
            messagebox.showerror("Cannot run", str(e))
            return
        self.show_results(report, folder)

    def results_clear(self):
        for widget in self.results.winfo_children():
            widget.destroy()

    def show_results(self, report, path):
        self.results_clear()
        tab = self.results
        self.tabs.tab(1, state="normal")
        self.tabs.select(1)
        summary = report["summary"]
        label(tab, "Mock comparison    /    " + report["config"]["mode"], size=20, bold=True).pack(anchor="w")
        label(tab, "Scripted replies only. The script does not interpret the images. No provider or billing data.",
              color=SLATE).pack(anchor="w", pady=6)
        cols = ["Arm", "Correct", "Accuracy", "Errors", "Empty / bad", "Tools", "Wall (ms)", "In", "Out", "Reason", "Tok / hit"]
        table = ttk.Treeview(tab, columns=cols, show="headings", height=5)
        for col in cols:
            table.heading(col, text=col)
            table.column(col, width=156 if col=="Arm" else 72, anchor="w" if col=="Arm" else "center")
        for a, desc in zip("ABCDE", ("Native", "Filtered", "Text", "Text + native", "Text + filtered")):
            r = summary["arms"][a]
            def count(k):
                n = r["usage"][k+"_tokens"]["total"]
                return "—" if n is None else n
            table.insert("", "end", values=(a+"   "+desc, f"{r['correct']} / {r['decisions']}",
                         f"{r['accuracy']:.1%}", r["statuses"].get("error",0), r["statuses"].get("empty",0) + r["statuses"].get("invalid",0),
                         r["tools"], f"{r['wall_seconds']*1000:.2f}", count("input"), count("output"),
                         count("reasoning"), r["tokens_per_correct"] if r["tokens_per_correct"] is not None else "—"))
        table.pack(fill="x", pady=12)
        label(tab, "Matched decisions", size=15, bold=True).pack(anchor="w")
        for pair, r in summary["pairs"].items():
            label(tab, f"{pair[0]} / {pair[1]}      Both correct   {r['both']}        {pair[0]} only   {r['left']}"
                       f"        {pair[1]} only   {r['right']}        Neither   {r['neither']}").pack(anchor="w", pady=2)
        label(tab, f"Run time   {summary['elapsed_seconds']*1000:.1f} ms    ·    Errors count as misses."
              "    —  unavailable or undefined. Reasoning is included in output.", color=SLATE).pack(anchor="w",pady=12)
        label(tab, "Private report and reviewed Windows key", bold=True).pack(anchor="w")
        location = ttk.Entry(tab)
        location.insert(0, str(path))
        location.configure(state="readonly")
        location.pack(fill="x",pady=6)
        button(tab,"Return to review",lambda:self.tabs.select(0),True).pack(anchor="w",pady=6)


if __name__ == "__main__":
    root = tk.Tk()
    app = Studio(root)
    if len(sys.argv) > 1:
        app.load(sys.argv[1])
    root.mainloop()
