import tkinter as tk
from tkinter import ttk, messagebox
from fpdf import FPDF
import os
import re

# ------------------ GLOBAL ------------------

brojaci = {"HV_SL": 0, "HV_MA": 0, "TV_MA": 0, "TV_SL": 0}
programi = []
koturi = []             # svi učitani koturi (baza)
prikaz_koturi = []      # trenutno filtrirani/sortirani za prikaz u tabeli

# MAPIRANJE LOKACIJA
LOKACIJA_OPIS = {
    "00150": "150 - Skladiste Makaza HV",
    "00180": "180 - Skladiste Slitera HV",
    "00220": "220 - Skladiste Pakovanja HV",
    "00120": "120 - Skladiste Dresira i Dcr-a"
}

# ------------------ POMOĆNE ------------------

def formatiraj(v):
    return str(v).strip() if v not in (None, "", "?") else "-"

def to_float_or_none(v):
    try:
        return float(str(v).replace(",", "."))
    except:
        return None

# --- Normalizacija brojeva ---

def normalize_decimal(val_raw):
    val_raw = str(val_raw).strip()
    if not val_raw or '.' not in val_raw:
        return '?'
    parts = val_raw.split('.')
    if len(parts) > 1:
        integer_part = re.sub(r'\D', '', parts[0])
        decimal_part = re.sub(r'\D', '', "".join(parts[1:]))
    else:
        return '?'
    try:
        full_value = float(f"{integer_part}.{decimal_part}")
        s = f"{full_value:.5f}".rstrip("0").rstrip(".")
        if '.' in s:
            s = s.lstrip('0')
            if s.startswith('.'):
                 s = '0' + s 
        return s if s else '0'
    except:
        return '?'

def normalize_sirina(sir_raw):
    sir = str(sir_raw).strip()
    sir = sir.lstrip('0')
    if not sir: return '?'
    if sir.isdigit() and int(sir) < 100:
        return '?'
    return sir


# ------------------ HIBRIDNI PARSER (FIKSNE POZICIJE) ------------------

def parse_line(line):
    linija = line.replace('\x00', '')
    if len(linija) < 100: # Osnovna provera dužine
        return None

    # 1. KOTUR (0-13)
    kotur_id = linija[0:13].strip()

    # 2. DEBLJINA (13-20)
    debljina_raw = linija[13:20].strip()
    debljina = normalize_decimal(debljina_raw)

    # 3. ŠIRINA (20-25)
    sirina_raw = linija[20:26].strip()
    sirina_digits = "".join([c for c in sirina_raw if c.isdigit()])
    sirina = normalize_sirina(sirina_digits)

    # 4. KVALITET (25-35)
    kvalitet = linija[25:35].strip().lstrip('0')

    # --- ISPRAVKA: FIKSNE POZICIJE ZA POVRŠINU, KLASU I LOKACIJU ---
    
    # 5. POVRŠINA (44-48) - Uzimamo tačno 4 karaktera
    povrsina = linija[44:48].strip()

    # 6. KLASA (48-49) - Tačno 1 karakter na poziciji 48
    klasa = linija[48:49].strip()

    # 7. LOKACIJA (50-55) - Tačno 5 karaktera
    lokacija_kod = linija[50:55].strip()
    lokacija_opis = LOKACIJA_OPIS.get(lokacija_kod, lokacija_kod) # Ako nema u mapi, prikaži kod

    # 8. NARUDŽBA, STAVKA I MASA (REGEX I DALJE RADI NAJBOLJE ZA OVAJ DEO)
    match = re.search(r"(\d{4}-\d{2}-\d{2})(\d{7})(\d{5})(\d{2})", linija)
    
    if match:
        datum_str = match.group(1)
        deo_nar = match.group(2).lstrip('0') 
        blok_sredina = match.group(3)         
        zadnje_dve = match.group(4)          
        
        narudzba_id = deo_nar + blok_sredina[:3]
        
        if blok_sredina.startswith("111"):
            stavka_id = "111"
        else:
            stavka_id = zadnje_dve + "0"
            
        # Traženje mase nakon datuma
        pozicija_kraja_bloka = linija.find(datum_str) + 10 + 7 + 5 + 3
        raw_masa = linija[pozicija_kraja_bloka : pozicija_kraja_bloka + 11].strip()
        
        if "." not in raw_masa:
            # Backup ako je pomereno
            m_masa = re.search(r"(\d{2}\.\d{7})", linija[pozicija_kraja_bloka-5:])
            masa = normalize_decimal(m_masa.group(1)) if m_masa else "?"
        else:
            masa = normalize_decimal(raw_masa)
    else:
        narudzba_id = "?"
        stavka_id = "?"
        masa = "?"

    if not kotur_id or debljina == "?":
        return None

    return {
        "kotur": kotur_id,
        "debljina": debljina,
        "sirina": sirina,
        "masa": masa,
        "kvalitet": kvalitet,
        "povrsina": povrsina,
        "klasa": klasa,          
        "lokacija": lokacija_opis, 
        "narudzba_id": narudzba_id,
        "stavka_id": stavka_id,
    }

# ------------------ UČITAVANJE IZVPROD.txt ------------------

def ucitaj_sve_podatke():
    global koturi, prikaz_koturi
    koturi = []
    prikaz_koturi = []

    fajl_ime = "IZVPROD.txt"
    if not os.path.exists(fajl_ime):
        messagebox.showerror("Greška", f"Fajl {fajl_ime} nije pronađen.")
        return

    try:
        with open(fajl_ime, "r", encoding="utf-16le", errors="replace") as f:
            for i, linija in enumerate(f):
                k = parse_line(linija)
                if k:
                    koturi.append(k)
                
        if not koturi:
            messagebox.showwarning("Učitavanje", "Učitano 0 kotura.")
            return

        prikaz_koturi = koturi.copy()
        popuni_tabelu()
        osvezi_listu_programa()
        messagebox.showinfo("Učitavanje", f"Učitano {len(koturi)} kotura iz IZVPROD.txt.")
    except Exception as e:
        messagebox.showerror("Greška u parsiranju", f"Došlo je do greške: {e}")

# ------------------ TABELA KOTURA ------------------

def popuni_tabelu():
    # očisti tabelu
    for item in tree.get_children():
        tree.delete(item)
    # popuni
    for i, k in enumerate(prikaz_koturi):
        tag = 'even' if i % 2 == 0 else 'odd'
        tree.insert('', 'end', values=(
            formatiraj(k.get('kotur')),
            formatiraj(k.get('debljina')),
            formatiraj(k.get('sirina')),
            formatiraj(k.get('masa')),
            formatiraj(k.get('kvalitet')),
            formatiraj(k.get('povrsina')),
            formatiraj(k.get('klasa')),      
            formatiraj(k.get('lokacija')),   
            formatiraj(k.get('narudzba_id')),
            formatiraj(k.get('stavka_id'))
        ), tags=(tag,))
    tree.tag_configure('even', background='white')
    tree.tag_configure('odd', background='#f3f3f3')

# ------------------ FILTERI I SORTIRANJE ------------------

def primeni_filtere():
    global prikaz_koturi
    prikaz_koturi = koturi.copy()

    # kvalitet filter
    kval = combo_kvalitet.get().strip()
    if kval and kval != "Sve":
        prikaz_koturi = [k for k in prikaz_koturi if k.get('kvalitet') == kval]

    # površina filter
    povr = combo_povrsina.get().strip()
    if povr and povr != "Sve":
        prikaz_koturi = [k for k in prikaz_koturi if k.get('povrsina') == povr]

    # širina range
    min_sir = entry_min_sirina.get().strip()
    max_sir = entry_max_sirina.get().strip()
    if min_sir:
        try:
            mn = int(min_sir)
            prikaz_koturi = [k for k in prikaz_koturi if k.get('sirina') and k['sirina'].isdigit() and int(k['sirina']) >= mn]
        except:
            pass
    if max_sir:
        try:
            mx = int(max_sir)
            prikaz_koturi = [k for k in prikaz_koturi if k.get('sirina') and k['sirina'].isdigit() and int(k['sirina']) <= mx]
        except:
            pass

    # debljina range
    min_deb = entry_min_deb.get().strip()
    max_deb = entry_max_deb.get().strip()
    if min_deb:
        try:
            mn = float(min_deb.replace(",", "."))
            prikaz_koturi = [k for k in prikaz_koturi if to_float_or_none(k.get('debljina')) is not None and to_float_or_none(k['debljina']) >= mn]
        except:
            pass
    if max_deb:
        try:
            mx = float(max_deb.replace(",", "."))
            prikaz_koturi = [k for k in prikaz_koturi if to_float_or_none(k.get('debljina')) is not None and to_float_or_none(k['debljina']) <= mx]
        except:
            pass

    # masa range
    min_masa = entry_min_masa.get().strip()
    max_masa = entry_max_masa.get().strip()
    if min_masa:
        try:
            mn = float(min_masa.replace(",", "."))
            prikaz_koturi = [k for k in prikaz_koturi if to_float_or_none(k.get('masa')) is not None and to_float_or_none(k['masa']) >= mn]
        except:
            pass
    if max_masa:
        try:
            mx = float(max_masa.replace(",", "."))
            prikaz_koturi = [k for k in prikaz_koturi if to_float_or_none(k.get('masa')) is not None and to_float_or_none(k['masa']) <= mx]
        except:
            pass

    # sortiranje
    sort_po = combo_sort.get().strip()
    if sort_po == "Masa":
        prikaz_koturi.sort(key=lambda k: to_float_or_none(k.get('masa')) or -1, reverse=True) 
    elif sort_po == "Debljina":
        prikaz_koturi.sort(key=lambda k: to_float_or_none(k.get('debljina')) or -1)
    elif sort_po == "Širina":
        prikaz_koturi.sort(key=lambda k: int(k['sirina']) if k.get('sirina') and k['sirina'].isdigit() else -1)
    elif sort_po == "Kotur":
        prikaz_koturi.sort(key=lambda k: int(k['kotur']))

    popuni_tabelu()

def reset_filtera():
    combo_kvalitet.set("Sve")
    combo_povrsina.set("Sve")
    entry_min_sirina.delete(0, tk.END)
    entry_max_sirina.delete(0, tk.END)
    entry_min_deb.delete(0, tk.END)
    entry_max_deb.delete(0, tk.END)
    entry_min_masa.delete(0, tk.END)
    entry_max_masa.delete(0, tk.END)
    combo_sort.set("Masa")
    global prikaz_koturi
    prikaz_koturi = koturi.copy()
    popuni_tabelu()

# ------------------ PRETRAGA ------------------

def pretrazi_kotur():
    kotur_broj = entry_kotur.get().strip()
    if not kotur_broj:
        messagebox.showwarning("Pretraga", "Unesite broj kotura.")
        return

    # traži u programu
    for p in programi:
        for k in p["koturi"]:
            if k.get("kotur") == kotur_broj:
                messagebox.showinfo("Rezultat", f"Kotur {kotur_broj} je deo programa: {p['broj']}")
                return

    # traži u slobodnim
    for k in koturi:
        if k.get("kotur") == kotur_broj:
            poruka = (f"Kotur {kotur_broj} je SLOBODAN.\n"
                      f"Debljina: {formatiraj(k.get('debljina'))}, Širina: {formatiraj(k.get('sirina'))}, Masa: {formatiraj(k.get('masa'))}\n"
                      f"Kvalitet: {formatiraj(k.get('kvalitet'))}, Površina: {formatiraj(k.get('povrsina'))}\n"
                      f"Klasa: {formatiraj(k.get('klasa'))}, Lokacija: {formatiraj(k.get('lokacija'))}\n"
                      f"Narudžba: {formatiraj(k.get('narudzba_id'))}, Stavka: {formatiraj(k.get('stavka_id'))}")
            messagebox.showinfo("Rezultat", poruka)
            return

    messagebox.showwarning("Rezultat", f"Kotur {kotur_broj} nije pronađen.")

# ------------------ STATUS LISTA ------------------

def osvezi_listu_programa():
    lista_programa.delete(0, tk.END)
    lista_programa.insert(tk.END, f"--- SLOBODNI KOTURI: {len(koturi)} ---")
    try:
        lista_programa.itemconfig(0, {'bg': 'lightgreen', 'fg': 'black'})
    except:
        pass
    for p in programi:
        lista_programa.insert(tk.END, f"{p['broj']} - {p['proces']} ({len(p['koturi'])} kotura)")

def obrisi_program():
    global koturi
    selektovan = lista_programa.curselection()
    if not selektovan or selektovan[0] == 0:
        messagebox.showwarning("Brisanje", "Nijedan program nije selektovan.")
        return

    indeks = selektovan[0] - 1
    
    if indeks < 0 or indeks >= len(programi):
         messagebox.showwarning("Brisanje", "Neispravan izbor programa.")
         return

    program = programi.pop(indeks)
    koturi.extend(program["koturi"])
    
    reset_filtera()
    osvezi_listu_programa()
    
    messagebox.showinfo("Brisanje", f"Program {program['broj']} je obrisan. Koturi vraćeni u bazu.")

# ------------------ PROGRAM I PDF ------------------

def generisi_broj_programa(proces, vrsta):
    if proces == "SLITOVANJE":
        if vrsta == "HTR":
            brojaci["HV_SL"] += 1
            return f"SL-HV-{brojaci['HV_SL']:03d}"
        elif vrsta == "TV":
            brojaci["TV_SL"] += 1
            return f"SL-TV-{brojaci['TV_SL']:03d}"
    elif proces == "MAKAZE":
        if vrsta == "HV":
            brojaci["HV_MA"] += 1
            return f"MA-HV-{brojaci['HV_MA']:03d}"
        elif vrsta == "TV":
            brojaci["TV_MA"] += 1
            return f"MA-TV-{brojaci['TV_MA']:03d}"
    return "?"

def napravi_program():
    global koturi, prikaz_koturi
    proces = combo_proces.get()
    vrsta = combo_vrsta.get()

    if not prikaz_koturi:
        messagebox.showwarning("Program", "Nema kotura u prikazu. Učitaj podatke ili resetuj filtere.")
        return

    broj = generisi_broj_programa(proces, vrsta)
    program = {
        "broj": broj,
        "proces": proces,
        "vrsta": vrsta,
        "koturi": prikaz_koturi.copy()
    }

    # ukloni iz baze one koje si ubacio u program
    baza_ids = set(k['kotur'] for k in program["koturi"])
    koturi = [k for k in koturi if k['kotur'] not in baza_ids]
    
    # Ažuriraj prikazane koture na novu bazu
    prikaz_koturi = koturi.copy()

    programi.append(program)
    osvezi_listu_programa()
    popuni_tabelu()
    messagebox.showinfo("Program", f"Program izrađen: {broj} ({len(program['koturi'])} kotura).")
    export_pdf(program)

def export_pdf(program):
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=12)

    # Definicija širina kolona u PDF-u (ukupno ~190mm)
    
    def header():
        pdf.set_font("Arial", "B", 12)
        pdf.cell(0, 8, f"Radni nalog - {program['broj']} ({program['proces']}/{program['vrsta']})", ln=True, align="C")
        pdf.set_font("Arial", "B", 7) 
        kolone_pdf = [
            ("Kotur", 16), ("Deb", 12), ("Sir", 12), ("Masa", 16),
            ("Kvalitet", 18), ("Pov", 10), ("Kl", 6), ("Lokacija", 45), ("Narudzba", 25), ("Stavka", 15)
        ]
        for naziv, sirina in kolone_pdf:
            pdf.cell(sirina, 7, txt=naziv, border=1)
        pdf.ln()

    pdf.add_page()
    header()
    pdf.set_font("Arial", size=7)

    for k in program["koturi"]:
        pdf.cell(16, 7, txt=formatiraj(k.get('kotur')), border=1)
        pdf.cell(12, 7, txt=formatiraj(k.get('debljina')), border=1)
        pdf.cell(12, 7, txt=formatiraj(k.get('sirina')), border=1)
        pdf.cell(16, 7, txt=formatiraj(k.get('masa')), border=1)
        pdf.cell(18, 7, txt=formatiraj(k.get('kvalitet')), border=1)
        pdf.cell(10, 7, txt=formatiraj(k.get('povrsina')), border=1)
        pdf.cell(6, 7, txt=formatiraj(k.get('klasa')), border=1)
        
        # Lokacija može biti dugačka, skrati ako treba za PDF
        lok = formatiraj(k.get('lokacija'))
        if len(lok) > 25: lok = lok[:25] + "..."
        pdf.cell(45, 7, txt=lok, border=1)
        
        pdf.cell(25, 7, txt=formatiraj(k.get('narudzba_id')), border=1)
        pdf.cell(15, 7, txt=formatiraj(k.get('stavka_id')), border=1, ln=True)

    try:
        out_name = f"{program['broj']}.pdf"
        pdf.output(out_name)
        messagebox.showinfo("PDF", f"PDF fajl '{out_name}' uspešno kreiran.")
    except Exception as e:
        messagebox.showerror("PDF greška", f"Ne mogu kreirati PDF: {e}")

# ------------------ GUI ------------------

root = tk.Tk()
root.title("Radni nalozi - Sliter i Makaze (IZVPROD.txt)")
try:
    root.state('zoomed')
except tk.TclError:
    pass

style = ttk.Style()
style.configure("TLabel", padding=5, font=("Arial", 10))
style.configure("TButton", padding=5, font=("Arial", 10, "bold"))
style.configure("TCombobox", padding=3, font=("Arial", 10))
style.configure("TLabelframe.Label", font=("Arial", 11, "bold"))

main_frame = ttk.Frame(root, padding="10 10 10 10")
main_frame.pack(fill="both", expand=True)

# Leva strana: kontrole
kontrole_frame = ttk.LabelFrame(main_frame, text="Alati", padding="10")
kontrole_frame.pack(side="left", fill="y", padx=10, pady=10)

# Učitavanje i program
ttk.Button(kontrole_frame, text="📥 Učitaj IZVPROD.txt", command=ucitaj_sve_podatke).pack(pady=5, fill="x")

ttk.Label(kontrole_frame, text="Proces:").pack(pady=(10, 0))
combo_proces = ttk.Combobox(kontrole_frame, values=["SLITOVANJE", "MAKAZE"], state="readonly", width=22)
combo_proces.set("MAKAZE")
combo_proces.pack(pady=5, fill="x")

ttk.Label(kontrole_frame, text="Vrsta:").pack(pady=(5, 0))
combo_vrsta = ttk.Combobox(kontrole_frame, values=["HTR", "HV", "TV"], state="readonly", width=22)
combo_vrsta.set("HV")
combo_vrsta.pack(pady=5, fill="x")

ttk.Button(kontrole_frame, text="▶️ Izradi program (trenutni prikaz)", command=napravi_program).pack(pady=10, fill="x")

# Pretraga
ttk.Label(kontrole_frame, text="Pretraga kotura (broj):").pack(pady=(10, 0))
entry_kotur = ttk.Entry(kontrole_frame, width=25)
entry_kotur.pack(pady=5, fill="x")
ttk.Button(kontrole_frame, text="🔍 Pretraži", command=pretrazi_kotur).pack(pady=5, fill="x")

# Filteri
filter_frame = ttk.LabelFrame(kontrole_frame, text="Filteri", padding="10")
filter_frame.pack(pady=10, fill="x")

ttk.Label(filter_frame, text="Kvalitet:").grid(row=0, column=0, sticky="w")
kvalitet_opcije = ["Sve", "DC01", "DC03", "DC04", "DX51", "S220", "S250", "HC260"] 
kvalitet_opcije = sorted(list(set(kvalitet_opcije)))
combo_kvalitet = ttk.Combobox(filter_frame, values=kvalitet_opcije, state="readonly", width=10)
combo_kvalitet.set("Sve")
combo_kvalitet.grid(row=0, column=1, padx=5, pady=2)

ttk.Label(filter_frame, text="Površina:").grid(row=0, column=2, sticky="w")
povrsina_opcije = ["Sve", "AM", "RX", "R", "UR", "U", "GALV", "BLTH", "Z", "N", "O"]
combo_povrsina = ttk.Combobox(filter_frame, values=povrsina_opcije, state="readonly", width=10)
combo_povrsina.set("Sve")
combo_povrsina.grid(row=0, column=3, padx=5, pady=2)

ttk.Label(filter_frame, text="Širina min/max:").grid(row=1, column=0, sticky="w")
entry_min_sirina = ttk.Entry(filter_frame, width=8)
entry_min_sirina.grid(row=1, column=1, padx=5)
entry_max_sirina = ttk.Entry(filter_frame, width=8)
entry_max_sirina.grid(row=1, column=2, padx=5)

ttk.Label(filter_frame, text="Debljina min/max:").grid(row=2, column=0, sticky="w")
entry_min_deb = ttk.Entry(filter_frame, width=8)
entry_min_deb.grid(row=2, column=1, padx=5)
entry_max_deb = ttk.Entry(filter_frame, width=8)
entry_max_deb.grid(row=2, column=2, padx=5)

ttk.Label(filter_frame, text="Masa min/max:").grid(row=3, column=0, sticky="w")
entry_min_masa = ttk.Entry(filter_frame, width=8)
entry_min_masa.grid(row=3, column=1, padx=5)
entry_max_masa = ttk.Entry(filter_frame, width=8)
entry_max_masa.grid(row=3, column=2, padx=5)

ttk.Label(filter_frame, text="Sortiraj po:").grid(row=4, column=0, sticky="w")
combo_sort = ttk.Combobox(filter_frame, values=["Kotur", "Širina", "Debljina", "Masa"], state="readonly", width=10)
combo_sort.set("Masa") 
combo_sort.grid(row=4, column=1, padx=5, pady=5)

ttk.Button(filter_frame, text="Primeni filtere", command=primeni_filtere).grid(row=5, column=0, columnspan=2, pady=8, sticky="we")
ttk.Button(filter_frame, text="Resetuj filtere", command=reset_filtera).grid(row=5, column=2, columnspan=2, pady=8, sticky="we")

# Status programa
status_frame = ttk.LabelFrame(kontrole_frame, text="Status programa", padding="10")
status_frame.pack(pady=10, fill="both")
lista_programa = tk.Listbox(status_frame, height=12, width=32, font=("Courier", 10))
lista_programa.pack(pady=5, fill="both", expand=True)
ttk.Button(status_frame, text="🗑️ Obriši selektovani program", command=obrisi_program).pack(pady=5, fill="x")

# Desna strana: tabela
tabela_frame = ttk.LabelFrame(main_frame, text="Raspoloživi koturi", padding="10")
tabela_frame.pack(side="left", fill="both", expand=True, padx=10, pady=10)

# Kolone 'Klasa' i 'Lokacija'
kolone = ('Kotur','Debljina','Širina','Masa (t)','Kvalitet','Površina','Klasa','Lokacija','Narudžba ID','Stavka ID')
tree = ttk.Treeview(tabela_frame, columns=kolone, show='headings')
for col in kolone:
    tree.heading(col, text=col)
    tree.column(col, anchor="center", width=100)

tree.column('Kotur', width=90)
tree.column('Klasa', width=50)       # Uža kolona
tree.column('Lokacija', width=200)   # Šira kolona zbog teksta

scroll = ttk.Scrollbar(tabela_frame, orient="vertical", command=tree.yview)
tree.configure(yscrollcommand=scroll.set)
tree.pack(side="left", fill="both", expand=True)
scroll.pack(side="right", fill="y")

# Start
reset_filtera()
root.mainloop()