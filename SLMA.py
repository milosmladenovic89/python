import tkinter as tk
from tkinter import ttk, messagebox
from fpdf import FPDF
import os
import re
import sys
import subprocess 

# ------------------ GLOBALNE VARIJABLE ------------------
brojaci = {"HV_SL": 0, "HV_MA": 0, "TV_MA": 0, "TV_SL": 0}
programi = [] # Lista kreiranih programa
koturi = [] # Baza slobodnih kotura
prikaz_koturi = [] # Trenutno filtrirani/sortirani koturi (za levu tabelu)

# MAPIRANJE LOKACIJA
LOKACIJA_OPIS = {
    "00150": "150 - Skladiste Makaza HV", "00180": "180 - Skladiste Slitera HV",
    "00220": "220 - Skladiste Pakovanja HV", "00120": "120 - Skladiste Dresira i Dcr-a",
    "0150": "150 - Skladiste Makaza HV", "0180": "180 - Skladiste Slitera HV",
    "0220": "220 - Skladiste Pakovanja HV", "0120": "120 - Skladiste Dresira i Dcr-a"
}

# ------------------ POMOCNE I OPERATIVNE FUNKCIJE ------------------

def formatiraj(v):
    """Formatira vrednost za prikaz u tabelama."""
    return str(v).strip() if v not in (None, "", "?") else "-"

def to_float_or_none(v):
    """Pokušava da konvertuje vrednost u float, prihvatajući zarez/tačku."""
    try:
        # Prihvata i zareze i tačke kao decimalne separatore
        return float(str(v).replace(",", "."))
    except:
        return None

def normalize_decimal(val_raw):
    """Normalizuje i čisti decimalne brojeve (npr. debljinu, masu)."""
    val_raw = str(val_raw).strip()
    if not val_raw or ('.' not in val_raw and ',' not in val_raw):
        return '?'
    
    val_raw = val_raw.replace(',', '.') 
    
    try:
        match = re.search(r"(\d*\.\d+)", val_raw)
        if not match: return '?'
        
        full_value = float(match.group(1))
        
        s = f"{full_value:.5f}".rstrip("0").rstrip(".")
        if '.' in s:
            s = s.lstrip('0')
            if s.startswith('.'):
                s = '0' + s 
        return s if s else '0'
    except:
        return '?'

def normalize_sirina(sir_raw):
    """Normalizuje širinu (uklanja vodeće nule, proverava validnost)."""
    sir = str(sir_raw).strip()
    sir = sir.lstrip('0')
    if not sir: return '?'
    if sir.isdigit() and int(sir) < 100:
        return '?'
    return sir

def normalize_povrsina(povrsina_raw):
    """Normalizuje površinu (samo velika slova)."""
    povrsina = "".join(c for c in povrsina_raw if c.isalpha() and c.isupper()) 
    return povrsina if povrsina else '?'

def parse_line(line):
    """Parsira jednu liniju IZVPROD.txt fajla i vraća rečnik kotura."""
    linija = line.replace('\x00', '')
    if len(linija) < 100:
        return None
    kotur_id = linija[0:13].strip()
    debljina_raw = linija[13:20].strip()
    debljina = normalize_decimal(debljina_raw)
    sirina_raw = linija[20:26].strip()
    sirina_digits = "".join([c for c in sirina_raw if c.isdigit()])
    sirina = normalize_sirina(sirina_digits)
    kvalitet = linija[25:35].strip().lstrip('0')
    povrsina_raw = linija[44:48].strip()
    povrsina = normalize_povrsina(povrsina_raw)
    klasa = linija[48:49].strip()
    lokacija_kod = linija[50:55].strip()
    lokacija_opis = LOKACIJA_OPIS.get(lokacija_kod, LOKACIJA_OPIS.get(lokacija_kod.lstrip('0'), lokacija_kod)) 
    
    narudzba_id = "?"
    stavka_id = "?"
    masa = "?"
    
    # Složena logika za izvlačenje narudzbe, stavke i mase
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
        
        # Pronalaženje mase na osnovu pozicije datuma
        pozicija_kraja_bloka = linija.find(datum_str) + 10 + 7 + 5 + 3
        raw_masa = linija[pozicija_kraja_bloka : pozicija_kraja_bloka + 11].strip()
        
        masa_pokusaj = normalize_decimal(raw_masa)
        if masa_pokusaj != '?':
            masa = masa_pokusaj
        else:
            m_masa = re.search(r"(\d{2}\.\d{7})", linija[pozicija_kraja_bloka-5:pozicija_kraja_bloka+20])
            masa_pokusaj = normalize_decimal(m_masa.group(1)) if m_masa else '?'
            if masa_pokusaj != '?':
                masa = masa_pokusaj

    if not kotur_id or debljina == "?":
        return None
        
    return {
        "kotur": kotur_id, "debljina": debljina, "sirina": sirina, "masa": masa,
        "kvalitet": kvalitet, "povrsina": povrsina, "klasa": klasa,          
        "lokacija": lokacija_opis, "narudzba_id": narudzba_id, "stavka_id": stavka_id,
    }

def ucitaj_sve_podatke():
    """Učitava podatke iz IZVPROD.txt i puni bazu kotura."""
    global koturi, prikaz_koturi, programi, brojaci
    
    koturi = []
    prikaz_koturi = []
    programi = [] # Brisanje svih programa pri ponovnom učitavanju
    brojaci = {"HV_SL": 0, "HV_MA": 0, "TV_MA": 0, "TV_SL": 0} 
    
    fajl_ime = "IZVPROD.txt"
    if not os.path.exists(fajl_ime):
        messagebox.showerror("Greska", f"Fajl {fajl_ime} nije pronaden.")
        return
    try:
        # Čitanje UTF-16LE, ignorišući greške
        with open(fajl_ime, "r", encoding="utf-16le", errors="ignore") as f:
            for i, linija in enumerate(f):
                k = parse_line(linija)
                if k:
                    koturi.append(k)
        if not koturi:
            messagebox.showwarning("Ucitavanje", "Ucitano 0 kotura.")
            return
            
        reset_filtera() 
        osvezi_listu_programa()
        messagebox.showinfo("Ucitavanje", f"Ucitano {len(koturi)} kotura iz IZVPROD.txt.")
    except Exception as e:
        messagebox.showerror("Greska u parsiranju/citanju fajla", f"Doslo je do greske: {e}")

def pretrazi_kotur():
    """Pretraga kotura po ID-u u bazi i programima."""
    kotur_broj = entry_kotur.get().strip()
    if not kotur_broj:
        messagebox.showwarning("Pretraga", "Unesite broj kotura.")
        return
    
    # 1. Provera u Programima
    for p in programi:
        for k in p["koturi"]:
            if k.get("kotur") == kotur_broj:
                status_p = "FINALIZOVAN" if p['status'] == 'finalizovan' else 'PRELIMINARNI'
                messagebox.showinfo("Rezultat", f"Kotur {kotur_broj} je deo programa: {p['broj']} (Status: {status_p})")
                return
                
    # 2. Provera u Slobodnoj bazi
    for k in koturi:
        if k.get("kotur") == kotur_broj:
            poruka = (f"Kotur {kotur_broj} je SLOBODAN.\n"
                      f"Debljina: {formatiraj(k.get('debljina'))}, Sirina: {formatiraj(k.get('sirina'))}, Masa: {formatiraj(k.get('masa'))} t\n"
                      f"Kvalitet: {formatiraj(k.get('kvalitet'))}, Povrsina: {formatiraj(k.get('povrsina'))}, Klasa: {formatiraj(k.get('klasa'))}\n"
                      f"Lokacija: {formatiraj(k.get('lokacija'))}\n"
                      f"Narudžba: {formatiraj(k.get('narudzba_id'))}, Stavka: {formatiraj(k.get('stavka_id'))}")
            messagebox.showinfo("Rezultat", poruka)
            return
            
    messagebox.showwarning("Rezultat", f"Kotur {kotur_broj} nije pronađen (ni u programima ni u slobodnoj bazi).")


def popuni_tabelu_slobodni(lista_kotura):
    """Puni Treeview tabelu raspoloživih kotura."""
    for item in tree_slobodni.get_children():
        tree_slobodni.delete(item)
    for i, k in enumerate(lista_kotura):
        tag = 'even' if i % 2 == 0 else 'odd'
        tree_slobodni.insert('', 'end', iid=k['kotur'], values=( 
            formatiraj(k.get('kotur')), formatiraj(k.get('debljina')), formatiraj(k.get('sirina')), formatiraj(k.get('masa')),
            formatiraj(k.get('kvalitet')), formatiraj(k.get('povrsina')), formatiraj(k.get('klasa')), formatiraj(k.get('lokacija')), 
            formatiraj(k.get('narudzba_id')), formatiraj(k.get('stavka_id'))
        ), tags=(tag,))
    tree_slobodni.tag_configure('even', background='white')
    tree_slobodni.tag_configure('odd', background='#f3f3f3')
    
def popuni_tabelu_program(lista_kotura):
    """Puni Treeview tabelu kotura u programu."""
    for item in tree_program.get_children():
        tree_program.delete(item)
    for i, k in enumerate(lista_kotura):
        tag = 'even' if i % 2 == 0 else 'odd'
        tree_program.insert('', 'end', iid=k['kotur'], values=( 
            formatiraj(k.get('kotur')), formatiraj(k.get('debljina')), formatiraj(k.get('sirina')), formatiraj(k.get('masa')),
            formatiraj(k.get('kvalitet')), formatiraj(k.get('povrsina')), formatiraj(k.get('klasa')), formatiraj(k.get('lokacija')), 
            formatiraj(k.get('narudzba_id')), formatiraj(k.get('stavka_id'))
        ), tags=(tag,))
    tree_program.tag_configure('even', background='white')
    tree_program.tag_configure('odd', background='#f3f3f3')

def primeni_filtere():
    """Filtrira globalnu listu kotura na osnovu unosa korisnika."""
    global prikaz_koturi
    
    prikaz_koturi = koturi.copy() 
    
    # Filteri po kvalitetu/površini
    kval = combo_kvalitet.get().strip()
    if kval and kval != "Sve":
        prikaz_koturi = [k for k in prikaz_koturi if k.get('kvalitet') == kval]
    povr = combo_povrsina.get().strip()
    if povr and povr != "Sve":
        prikaz_koturi = [k for k in prikaz_koturi if k.get('povrsina') == povr]
        
    # Sirina
    min_sir = entry_min_sirina.get().strip()
    max_sir = entry_max_sirina.get().strip()
    if min_sir:
        try:
            mn = int(min_sir)
            prikaz_koturi = [k for k in prikaz_koturi if k.get('sirina') and k['sirina'].isdigit() and int(k['sirina']) >= mn]
        except ValueError:
            pass
    if max_sir:
        try:
            mx = int(max_sir)
            prikaz_koturi = [k for k in prikaz_koturi if k.get('sirina') and k['sirina'].isdigit() and int(k['sirina']) <= mx]
        except ValueError:
            pass
            
    # Debljina
    min_deb = entry_min_deb.get().strip()
    max_deb = entry_max_deb.get().strip()
    if min_deb:
        try:
            mn = float(min_deb.replace(",", "."))
            prikaz_koturi = [k for k in prikaz_koturi if to_float_or_none(k.get('debljina')) is not None and to_float_or_none(k['debljina']) >= mn]
        except ValueError:
            pass
    if max_deb:
        try:
            mx = float(max_deb.replace(",", "."))
            prikaz_koturi = [k for k in prikaz_koturi if to_float_or_none(k.get('debljina')) is not None and to_float_or_none(k['debljina']) <= mx]
        except ValueError:
            pass
            
    # Masa
    min_masa = entry_min_masa.get().strip()
    max_masa = entry_max_masa.get().strip()
    if min_masa:
        try:
            mn = float(min_masa.replace(",", "."))
            prikaz_koturi = [k for k in prikaz_koturi if to_float_or_none(k.get('masa')) is not None and to_float_or_none(k['masa']) >= mn]
        except ValueError:
            pass
    if max_masa:
        try:
            mx = float(max_masa.replace(",", "."))
            prikaz_koturi = [k for k in prikaz_koturi if to_float_or_none(k.get('masa')) is not None and to_float_or_none(k['masa']) <= mx]
        except ValueError:
            pass
            
    # Sortiranje
    sort_po = combo_sort.get().strip()
    if sort_po == "Masa":
        prikaz_koturi.sort(key=lambda k: to_float_or_none(k.get('masa')) or -1, reverse=True) 
    elif sort_po == "Debljina":
        prikaz_koturi.sort(key=lambda k: to_float_or_none(k.get('debljina')) or -1)
    elif sort_po == "Sirina":
        prikaz_koturi.sort(key=lambda k: int(k['sirina']) if k.get('sirina') and k['sirina'].isdigit() else -1, reverse=True)
    elif sort_po == "Kotur":
        prikaz_koturi.sort(key=lambda k: k['kotur'])
        
    popuni_tabelu_slobodni(prikaz_koturi)
    tabela_frame_slobodni.configure(text=f"Raspolozivi koturi ({len(prikaz_koturi)} - Filtrirani)")

def reset_filtera(update_gui=True):
    """Resetuje filtere na podrazumevane vrednosti."""
    combo_kvalitet.set("Sve")
    combo_povrsina.set("Sve")
    entry_min_sirina.delete(0, tk.END)
    entry_max_sirina.delete(0, tk.END)
    entry_min_deb.delete(0, tk.END)
    entry_max_deb.delete(0, tk.END)
    entry_min_masa.delete(0, tk.END)
    entry_max_masa.delete(0, tk.END)
    combo_sort.set("Sirina")
    
    if update_gui:
        global prikaz_koturi
        prikaz_koturi = koturi.copy()
        # Podrazumevano sortiranje po širini opadajuće
        prikaz_koturi.sort(key=lambda k: int(k['sirina']) if k.get('sirina') and k['sirina'].isdigit() else -1, reverse=True)
        popuni_tabelu_slobodni(prikaz_koturi)
        tabela_frame_slobodni.configure(text=f"Raspolozivi koturi ({len(koturi)} - Svi)") 
        
        izadji_iz_izmene() 

def update_program_mode_buttons(program_index, program_name="", napomena=""):
    """Ažurira stanje dugmadi i labela u zavisnosti od izabranog programa."""
    is_program_selected = (program_index != -1)
    is_program_finalized = False
    is_program_draft = False
    
    if is_program_selected:
        program = programi[program_index]
        is_program_finalized = (program.get('status') == 'finalizovan')
        is_program_draft = (program.get('status') == 'nacrt')

    # Dugmad za izmenu (samo draft)
    edit_state = tk.NORMAL if is_program_draft and is_program_selected else tk.DISABLED
    
    btn_dodaj_u_program.config(state=edit_state) 
    btn_izbaci_iz_program.config(state=edit_state)
    btn_sacuvaj_napomenu.config(state=edit_state)
    
    text_napomena.config(state=tk.NORMAL if is_program_draft and is_program_selected else tk.DISABLED)
    
    # Dugmad za operacije 
    action_state = tk.NORMAL if is_program_selected else tk.DISABLED
    
    btn_finaliziraj_program.config(state=tk.NORMAL if is_program_draft and is_program_selected else tk.DISABLED)
    btn_obrisi_program.config(state=action_state) 
    
    # Dugmad za štampu
    btn_stampaj_preliminarni.config(state=tk.NORMAL if is_program_draft and is_program_selected else tk.DISABLED)
    btn_stampaj_finalni.config(state=tk.NORMAL if is_program_finalized else tk.DISABLED)
    
    # OVO KONTROLIŠE osvezi_listu_programa ZBOG NOVOG OGRANIČENJA
    # btn_izradi_program.config(state=tk.NORMAL) 
    
    if is_program_selected:
        if is_program_finalized:
            status_text = "FINALIZOVAN (Samo Finalna Štampa/Brisanje)"
        elif is_program_draft:
            status_text = "PRELIMINARNI (Izmena/Preliminarna Štampa/Finalizacija)"
        else:
             status_text = "Status nepoznat"
             
        tabela_frame_program.configure(text=f"Koturi u programu: {program_name} (Status: {status_text})")
        
        # Obezbediti da je polje 'napomena' aktivirano pre brisanja/ubacivanja teksta
        text_napomena.config(state=tk.NORMAL)
        text_napomena.delete("1.0", tk.END)
        text_napomena.insert("1.0", napomena)
        if is_program_finalized or not is_program_selected:
             text_napomena.config(state=tk.DISABLED) 
             
    else:
        tabela_frame_program.configure(text=f"Koturi u programu: Nema selektovanog programa")
        text_napomena.config(state=tk.DISABLED)
        text_napomena.delete("1.0", tk.END)

def on_program_select(event):
    """Rukuje izborom programa iz ListBox-a."""
    selektovan = lista_programa.curselection()
    
    if not selektovan:
        izadji_iz_izmene()
        return
        
    indeks_liste = selektovan[0]
    
    if indeks_liste == 0:
        # Izabran je red "SLOBODNI KOTURI"
        trenutno_izabran_program.set(-1)
        popuni_tabelu_program([]) 
        update_program_mode_buttons(-1)
        return
    else:
        # Izabran je program
        program_index = indeks_liste - 1
        if program_index < 0 or program_index >= len(programi):
            izadji_iz_izmene()
            return
            
        program = programi[program_index]
        # Sortiranje kotura u programu po širini opadajuće
        program['koturi'].sort(key=lambda k: int(k['sirina']) if k.get('sirina') and k['sirina'].isdigit() else -1, reverse=True)
        
        popuni_tabelu_program(program["koturi"])
        
        trenutno_izabran_program.set(program_index)
        update_program_mode_buttons(program_index, program['broj'], program.get('napomena', ''))

def izadji_iz_izmene():
    """Funkcija koja resetuje selekciju u listi programa i vraća prikaz na slobodne koture."""
    lista_programa.selection_clear(0, tk.END)
    if lista_programa.size() > 0:
        lista_programa.selection_set(0) # Automatski se selektuje "SLOBODNI KOTURI"
    trenutno_izabran_program.set(-1)
    popuni_tabelu_program([]) 
    update_program_mode_buttons(-1)
    
    
def dodaj_u_program():
    """Premešta selektovane koture iz slobodne baze u trenutno izabrani program."""
    program_index = trenutno_izabran_program.get()
    
    if program_index == -1 or programi[program_index].get('status') == 'finalizovan':
        messagebox.showwarning("Dodavanje", "Nijedan PRELIMINARNI program nije izabran za izmenu.")
        return
        
    selektovani_itemi = tree_slobodni.selection() 

    if not selektovani_itemi:
        messagebox.showwarning("Dodavanje", "Nijedan kotur nije selektovan u listi raspoloživih kotura (leva tabela).")
        return

    program = programi[program_index]
    
    ids_za_dodavanje = set(selektovani_itemi)
    postojeci_ids_u_programu = set(k['kotur'] for k in program['koturi'])
    
    novi_koturi = []
    
    global koturi
    koturi_nakon_dodavanja = []
    
    for k in koturi:
        if k['kotur'] in ids_za_dodavanje and k['kotur'] not in postojeci_ids_u_programu:
            novi_koturi.append(k)
        else:
            koturi_nakon_dodavanja.append(k)

    if not novi_koturi:
        messagebox.showwarning("Dodavanje", "Svi selektovani koturovi su vec u programu ili su vec premešteni.")
        return

    program['koturi'].extend(novi_koturi)
    koturi = koturi_nakon_dodavanja 
    
    primeni_filtere() 
    osvezi_listu_programa()
    on_program_select(None) 
    
    messagebox.showinfo("Dodavanje", f"Uspešno dodato {len(novi_koturi)} kotura u program {program['broj']}.")

def izbaci_iz_programa():
    """Vraća selektovane koture iz programa u slobodnu bazu."""
    program_index = trenutno_izabran_program.get()
    
    if program_index == -1 or programi[program_index].get('status') == 'finalizovan':
         messagebox.showwarning("Izbacivanje", "Nijedan PRELIMINARNI program nije selektovan za izmenu.")
         return
         
    selektovani_itemi = tree_program.selection() 
    
    if not selektovani_itemi:
        messagebox.showwarning("Izbacivanje", "Nijedan kotur nije selektovan u tabeli programa za izbacivanje.")
        return
        
    ids_za_izbacivanje = set(selektovani_itemi)
    program = programi[program_index]
    
    koturi_za_vracanje = []
    nova_lista_programa = []
    
    for k in program['koturi']:
        if k['kotur'] in ids_za_izbacivanje:
            koturi_za_vracanje.append(k)
        else:
            nova_lista_programa.append(k)

    if not koturi_za_vracanje:
        messagebox.showwarning("Izbacivanje", "Nijedan selektovani kotur nije pronađen u programu.")
        return

    program['koturi'] = nova_lista_programa
    
    global koturi
    koturi.extend(koturi_za_vracanje) 
    
    primeni_filtere() 
    osvezi_listu_programa()
    on_program_select(None) 
    
    messagebox.showinfo("Izbacivanje", f"Uspešno izbačeno {len(koturi_za_vracanje)} kotura iz programa {program['broj']} i vraćeno u slobodnu bazu.")

def sacuvaj_napomenu():
    """Čuva napomenu za trenutno izabrani program (ako je preliminarni)."""
    program_index = trenutno_izabran_program.get()
    if program_index == -1 or programi[program_index].get('status') == 'finalizovan':
        messagebox.showwarning("Napomena", "Nijedan PRELIMINARNI program nije selektovan za izmenu napomene.")
        return
        
    text_napomena.config(state=tk.NORMAL)
    napomena = text_napomena.get("1.0", tk.END).strip()
    programi[program_index]['napomena'] = napomena
    messagebox.showinfo("Napomena", f"Napomena za program {programi[program_index]['broj']} je sačuvana.")
    
    if trenutno_izabran_program.get() != -1 and programi[trenutno_izabran_program.get()].get('status') == 'finalizovan':
         text_napomena.config(state=tk.DISABLED)


def osvezi_listu_programa():
    """Osvežava ListBox sa programima, njihovim statusima i kontroliše dugme za kreiranje novog programa."""
    lista_programa.delete(0, tk.END)
    
    lista_programa.insert(tk.END, f"--- SLOBODNI KOTURI: {len(koturi)} ---")
    try:
        lista_programa.itemconfig(0, {'bg': 'lightgreen', 'fg': 'black'})
    except:
        pass
        
    postoji_preliminarni = False
        
    for i, p in enumerate(programi):
        status_text = "FINALIZOVAN" if p.get('status') == 'finalizovan' else 'PRELIMINARNI'
        display_text = f"{p['broj']} - {p['proces']} ({len(p['koturi'])} kotura) [{status_text}]"
        lista_programa.insert(tk.END, display_text)
        
        if p.get('status') == 'finalizovan':
             lista_programa.itemconfig(i + 1, {'bg': '#f0f0f0', 'fg': 'gray20'}) 
        else: # nacrt
             lista_programa.itemconfig(i + 1, {'bg': 'lightblue', 'fg': 'black'})
             postoji_preliminarni = True # Pronađen je preliminarni program

    # KLJUČNA PROMENA: Kontrola dugmeta za kreiranje novog programa
    if postoji_preliminarni:
        btn_izradi_program.config(state=tk.DISABLED)
    else:
        btn_izradi_program.config(state=tk.NORMAL)


def obrisi_program():
    """Briše izabrani program i vraća sve njegove koture u slobodnu bazu."""
    global koturi
    selektovan = lista_programa.curselection()
    if not selektovan or selektovan[0] == 0:
        messagebox.showwarning("Brisanje", "Nijedan program nije selektovan za brisanje. Selektujte red sa imenom programa.")
        return
        
    indeks = selektovan[0] - 1
    if indeks < 0 or indeks >= len(programi):
        messagebox.showwarning("Brisanje", "Neispravan izbor programa.")
        return
    
    program = programi[indeks]
    status_msg = "Finalizovan" if program.get('status') == 'finalizovan' else 'Preliminarni'

    if not messagebox.askyesno("Potvrda brisanja", f"Da li ste sigurni da želite obrisati program {program['broj']} (Status: {status_msg})? Svi koturi će biti vraćeni u bazu."):
        return
        
    program_za_brisanje = programi.pop(indeks)
    koturi.extend(program_za_brisanje["koturi"])
    
    reset_filtera() 
    osvezi_listu_programa()
    
    messagebox.showinfo("Brisanje", f"Program {program_za_brisanje['broj']} je obrisan. {len(program_za_brisanje['koturi'])} kotura vraceno u bazu.")
    izadji_iz_izmene() 


def generisi_broj_programa(proces, vrsta):
    """Generiše novi jedinstveni broj programa na osnovu procesa i vrste."""
    if proces == "SLITOVANJE":
        if vrsta in ["HTR", "HV"]:
            brojaci["HV_SL"] += 1
            return f"SL-HV-{brojaci['HV_SL']:03d}"
        elif vrsta == "TV":
            brojaci["TV_SL"] += 1
            return f"SL-TV-{brojaci['TV_SL']:03d}"
    elif proces == "MAKAZE":
        if vrsta in ["HTR", "HV"]:
            brojaci["HV_MA"] += 1
            return f"MA-HV-{brojaci['HV_MA']:03d}"
        elif vrsta == "TV":
            brojaci["TV_MA"] += 1
            return f"MA-TV-{brojaci['TV_MA']:03d}"
    return "?"

def napravi_program():
    """Kreira novi program od trenutno filtriranih kotura."""
    global koturi, prikaz_koturi
    proces = combo_proces.get()
    vrsta = combo_vrsta.get()
    
    # KLJUČNA PROMENA: Zabrana kreiranja ako postoji preliminarni program
    if any(p.get('status') == 'nacrt' for p in programi):
         messagebox.showwarning("Program", "Kreiranje novog programa nije dozvoljeno dok postoji preliminarni program (status: PRELIMINARNI/NACRT). Morate ga finalizovati ili obrisati.")
         return
         
    if not prikaz_koturi:
        messagebox.showwarning("Program", "Nema kotura u trenutno filtriranom prikazu (leva tabela). Prvo ucitajte podatke i primenite zeljene filtere.")
        return
    if not (proces and vrsta):
        messagebox.showwarning("Program", "Morate odabrati Proces i Vrstu.")
        return
        
    if not messagebox.askyesno("Potvrda izrade", f"Da li želite da napravite program od {len(prikaz_koturi)} kotura? (Svi filtrirani koturi će biti premešteni u program.)"):
        return

    broj = generisi_broj_programa(proces, vrsta)
    program = {
        "broj": broj, "proces": proces, "vrsta": vrsta, "koturi": prikaz_koturi.copy(), 
        "napomena": "", "status": "nacrt"
    }
    # Uklanjanje kotura iz slobodne baze
    baza_ids = set(k['kotur'] for k in program["koturi"])
    koturi = [k for k in koturi if k['kotur'] not in baza_ids]
    programi.append(program)
    
    reset_filtera(update_gui=False) 
    
    osvezi_listu_programa()
    
    # Selektovanje novog programa
    lista_programa.selection_clear(0, tk.END)
    lista_programa.selection_set(len(programi)) 
    on_program_select(None)
    
    primeni_filtere() 
    
    messagebox.showinfo("Program", f"Program izrađen kao NACRT: {broj} ({len(program['koturi'])} kotura).")


def finaliziraj_program():
    """Menja status programa u 'finalizovan' i onemogućava dalju izmenu."""
    program_index = trenutno_izabran_program.get()
    if program_index == -1 or programi[program_index].get('status') == 'finalizovan':
        messagebox.showwarning("Finalizacija", "Morate selektovati PRELIMINARNI program za finalizaciju.")
        return
        
    program = programi[program_index]
            
    if not messagebox.askyesno("Potvrda finalizacije", f"Da li ste sigurni da želite finalizovati program {program['broj']}? Program više neće biti moguće menjati (dodavati/izbacivati koture/menjati napomenu)."):
        return
            
    program['status'] = 'finalizovan'
    osvezi_listu_programa() 
    on_program_select(None) 
    messagebox.showinfo("Finalizacija", f"Program {program['broj']} je finalizovan. Sada je dostupna samo finalna štampa i brisanje.")

def stampaj_preliminarni():
    """Pokreće generisanje PDF-a za preliminarni program."""
    program_index = trenutno_izabran_program.get()
    if program_index == -1 or programi[program_index].get('status') == 'finalizovan':
        messagebox.showwarning("Štampa", "Morate selektovati PRELIMINARNI program za probnu štampu.")
        return
        
    program = programi[program_index]
    export_pdf(program, status_tip="PRELIMINARNI")

def stampaj_finalni():
    """Pokreće generisanje PDF-a za finalizovani program."""
    program_index = trenutno_izabran_program.get()
    if program_index == -1 or programi[program_index].get('status') == 'nacrt':
        messagebox.showwarning("Štampa", "Morate selektovati FINALIZOVANI program za finalnu štampu.")
        return
        
    program = programi[program_index]
    export_pdf(program, status_tip="FINALNI DOKUMENT")

def clean_for_pdf(text):
    """
    Agresivno čisti string, uklanja šumnike i ne-ASCII karaktere
    kako bi se izbegle greške u FPDF biblioteci.
    """
    if text is None:
        return "-"
    if not isinstance(text, str):
        text = str(text)
        
    text = text.strip()
    
    # 1. ZAMENA ŠUMNIKA
    text = (text.replace('š', 's').replace('đ', 'dj').replace('č', 'c').replace('ć', 'c').replace('ž', 'z')
                .replace('Š', 'S').replace('Đ', 'Dj').replace('Č', 'C').replace('Ć', 'C').replace('Ž', 'Z'))
    
    # 2. KONVERZIJA DECIMALNIH SIMBOLA
    text = text.replace(',', '.')

    # 3. KONAČNA, AGRESIVNA PROVERA: Zadrži samo čiste ASCII karaktere (32-126)
    allowed_chars = set(chr(i) for i in range(32, 127))
    allowed_control = {9, 10, 13} 

    cleaned_text = []
    for c in text:
        if c in allowed_chars:
            cleaned_text.append(c)
        elif ord(c) in allowed_control:
            cleaned_text.append(c)

    text = ''.join(cleaned_text)

    # 4. Normalizacija whitespace-a
    text = text.replace('\r\n', '\n').replace('\r', '\n') 
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text if text else '-'


def export_pdf(program, status_tip):
    """
    Generiše PDF radni nalog za izabrani program.
    Optimisano za ispis naslova i ukupne mase u odvojenim redovima.
    """
    pdf = FPDF(orientation='L', unit='mm', format='A4') 
    pdf.set_auto_page_break(auto=True, margin=12)
    FONT_FAMILY = "Helvetica" 
    pdf.set_font(FONT_FAMILY, "", 10) 
    
    # Definicija kolona za PDF: (Naziv, Širina)
    kolone_pdf_data = [
        ("Kotur", 25), ("Debljina", 15), ("Sirina", 15), ("Masa (t)", 17),
        ("Kvalitet", 18), ("Pov", 10), ("Kl", 6), ("Lokacija", 75), 
        ("Narudzba ID", 25), ("Stavka ID", 15)
    ]
    
    def header(status_tip):
        """Štampa zaglavlje (naslov i imena kolona)."""
        pdf.set_font(FONT_FAMILY, "B", 12)
        
        # PRVI RED: Naslov dokumenta
        naslov = f"Radni nalog - {program['broj']} ({program['proces']}/{program['vrsta']}) [Status: {status_tip}]"
        naslov = clean_for_pdf(naslov) 
        pdf.cell(0, 8, txt=naslov, border=0, ln=1, align="C") 

        # DRUGI RED: ZAGLAVLJE TABELE
        pdf.set_font(FONT_FAMILY, "B", 7) 
        
        for naziv, sirina in kolone_pdf_data:
            naziv_ispis = clean_for_pdf(naziv) 
                
            if naziv == kolone_pdf_data[-1][0]: 
                 # Poslednja kolona u redu postavlja ln=1 da pređe u novi red
                 pdf.cell(sirina, 7, txt=naziv_ispis, border=1, align='C', ln=1)
            else:
                 pdf.cell(sirina, 7, txt=naziv_ispis, border=1, align='C', ln=0)

        pdf.set_font(FONT_FAMILY, size=7)
    
    try:
        pdf.add_page()
        header(status_tip)
        
        ukupna_masa = 0

        # ISPIS REDOVA TABELE
        for k in program["koturi"]:
            if pdf.get_y() > 185: 
                pdf.add_page()
                header(status_tip)
                
            masa_val = to_float_or_none(k.get('masa'))
            if masa_val:
                ukupna_masa += masa_val
                
            data_raw = [
                k.get('kotur'), k.get('debljina'), k.get('sirina'), k.get('masa'),
                k.get('kvalitet'), k.get('povrsina'), k.get('klasa'), k.get('lokacija'),
                k.get('narudzba_id'), k.get('stavka_id')
            ]
            
            data = [clean_for_pdf(formatiraj(v)) for v in data_raw]
            
            for i, ((naziv, sirina), vrednost) in enumerate(zip(kolone_pdf_data, data)):
                
                vrednost = vrednost if vrednost else '-'
                
                is_numeric = naziv in ("Debljina", "Sirina", "Masa (t)")
                align = 'R' if is_numeric else 'C' if naziv in ("Kl", "Pov") else 'L' 
                
                if i == len(kolone_pdf_data) - 1:
                    pdf.cell(sirina, 7, txt=vrednost, border=1, align=align, ln=1)
                else:
                    pdf.cell(sirina, 7, txt=vrednost, border=1, align=align, ln=0)

        # ISPIS NAPOMENE
        pdf.ln(5) 
        napomena = program.get('napomena', '').strip()
        
        if napomena:
            pdf.set_font(FONT_FAMILY, "B", 8) 
            pdf.cell(0, 5, txt=clean_for_pdf("Napomena:"), border=0, ln=1, align="L")
            
            pdf.set_font(FONT_FAMILY, "", 8)
            napomena_text = clean_for_pdf(napomena) 
            pdf.multi_cell(0, 4, txt=napomena_text, border=0, align="L")
            pdf.ln(2) 
            
        # ZAVRŠNI RED: UKUPNA MASA I BROJ
        pdf.set_font(FONT_FAMILY, "B", 10)
        
        ukupno_text = f"UKUPNO: {len(program['koturi'])} kotura, Ukupna masa: {ukupna_masa:.3f} tona"
        ukupno_text = clean_for_pdf(ukupno_text)
            
        pdf.cell(0, 7, txt=ukupno_text, border=0, ln=1, align="R") 

        # KREIRANJE I OTVARANJE PDF FAJLA
        file_status = "Final" if status_tip == "FINALNI DOKUMENT" else "Prelim"
        out_name = f"{program['broj']}_{file_status}.pdf"
        
        pdf.output(out_name)
        
        # Otvaranje fajla
        if sys.platform.startswith('win'):
            os.startfile(out_name)
        else:
            subprocess.call(('xdg-open' if sys.platform.startswith('linux') else 'open', out_name))

        return True 
        
    except Exception as e:
        messagebox.showerror("PDF GRESKA", f"Nije uspelo kreiranje i/ili otvaranje PDF-a. Detalji: {e}")
        return False


# ------------------ GUI INICIJALIZACIJA ------------------

root = tk.Tk()
root.title("Radni nalozi - Sliter i Makaze (IZVPROD.txt)")

global trenutno_izabran_program
trenutno_izabran_program = tk.IntVar(value=-1)

# Maksimalizacija prozora
try:
    if sys.platform.startswith('win'):
        root.state('zoomed')
    elif sys.platform.startswith('linux') or sys.platform.startswith('darwin'):
        root.attributes('-zoomed', True)
except tk.TclError:
    pass

# Stilovi za moderniji izgled
style = ttk.Style()
style.configure("TLabel", padding=1, font=("Arial", 9)) 
style.configure("TButton", padding=3, font=("Arial", 9, "bold"))
style.configure("TCombobox", padding=1, font=("Arial", 9))
style.configure("TLabelframe.Label", font=("Arial", 10, "bold"))
style.configure("Treeview.Heading", font=("Arial", 10, "bold")) 
style.configure("Treeview", rowheight=22) 


main_frame = ttk.Frame(root, padding="5 5 5 5") 
main_frame.pack(fill="both", expand=True)

# ------------------ Leva strana: Kontrole ------------------
kontrole_frame = ttk.LabelFrame(main_frame, text="Alati i Filteri", padding="3 5 3 5") 
kontrole_frame.pack(side="left", fill="y", padx=5, pady=5) 

# Učitavanje, Izbor procesa, Pretraga
ttk.Button(kontrole_frame, text="📥 Učitaj IZVPROD.txt", command=ucitaj_sve_podatke).pack(pady=3, fill="x")

program_frame = ttk.Frame(kontrole_frame)
program_frame.pack(pady=5, fill="x") 
ttk.Label(program_frame, text="Proces:", padding=1).grid(row=0, column=0, sticky="w")
combo_proces = ttk.Combobox(program_frame, values=["SLITOVANJE", "MAKAZE"], state="readonly", width=12)
combo_proces.set("MAKAZE")
combo_proces.grid(row=0, column=1, sticky="e", padx=3)

ttk.Label(program_frame, text="Vrsta:", padding=1).grid(row=1, column=0, sticky="w")
combo_vrsta = ttk.Combobox(program_frame, values=["HTR", "HV", "TV"], state="readonly", width=12)
combo_vrsta.set("HV")
combo_vrsta.grid(row=1, column=1, sticky="e", padx=3)

btn_izradi_program = ttk.Button(kontrole_frame, text="▶️ Izradi NOVI program (trenutni prikaz)", command=napravi_program)
btn_izradi_program.pack(pady=(3, 8), fill="x")

ttk.Label(kontrole_frame, text="Pretraga kotura (broj):", padding=1).pack(pady=(3, 0))
entry_kotur = ttk.Entry(kontrole_frame, width=25)
entry_kotur.pack(pady=3, fill="x")
ttk.Button(kontrole_frame, text="🔍 Pretraži", command=pretrazi_kotur).pack(pady=3, fill="x")

# Filteri 
filter_frame = ttk.LabelFrame(kontrole_frame, text="Filteri", padding="3")
filter_frame.pack(pady=5, fill="x") 

kval_pov_frame = ttk.Frame(filter_frame)
kval_pov_frame.pack(fill="x", pady=1)

ttk.Label(kval_pov_frame, text="Kvalitet:", padding=1).grid(row=0, column=0, sticky="w")
kvalitet_opcije = ["Sve", "DC01", "DC03", "DC04", "DC01EK", "TH520", "S355MC", "S235JR+AR", "D011"] 
kvalitet_opcije = sorted(list(set(kvalitet_opcije)))
combo_kvalitet = ttk.Combobox(kval_pov_frame, values=kvalitet_opcije, state="readonly", width=10)
combo_kvalitet.set("Sve")
combo_kvalitet.grid(row=0, column=1, padx=3, pady=1, sticky="e")

ttk.Label(kval_pov_frame, text="Površina:", padding=1).grid(row=1, column=0, sticky="w")
povrsina_opcije = ["Sve", "AG", "AM", "BST", "LU", "BM", "BFS"]
povrsina_opcije = sorted(list(set(povrsina_opcije)))
combo_povrsina = ttk.Combobox(kval_pov_frame, values=povrsina_opcije, state="readonly", width=10)
combo_povrsina.set("Sve")
combo_povrsina.grid(row=1, column=1, padx=3, pady=1, sticky="e")

kval_pov_frame.grid_columnconfigure(1, weight=1)

grid_filter_frame = ttk.Frame(filter_frame)
grid_filter_frame.pack(fill="x", pady=3)

ttk.Label(grid_filter_frame, text="Širina (mm):", padding=1).grid(row=0, column=0, sticky="w")
entry_min_sirina = ttk.Entry(grid_filter_frame, width=6, justify='center')
entry_min_sirina.grid(row=0, column=1, padx=1)
ttk.Label(grid_filter_frame, text="-", padding=1).grid(row=0, column=2)
entry_max_sirina = ttk.Entry(grid_filter_frame, width=6, justify='center')
entry_max_sirina.grid(row=0, column=3, padx=1)

ttk.Label(grid_filter_frame, text="Debljina (mm):", padding=1).grid(row=1, column=0, sticky="w")
entry_min_deb = ttk.Entry(grid_filter_frame, width=6, justify='center')
entry_min_deb.grid(row=1, column=1, padx=1)
ttk.Label(grid_filter_frame, text="-", padding=1).grid(row=1, column=2)
entry_max_deb = ttk.Entry(grid_filter_frame, width=6, justify='center')
entry_max_deb.grid(row=1, column=3, padx=1)

ttk.Label(grid_filter_frame, text="Masa (t):", padding=1).grid(row=2, column=0, sticky="w")
entry_min_masa = ttk.Entry(grid_filter_frame, width=6, justify='center')
entry_min_masa.grid(row=2, column=1, padx=1)
ttk.Label(grid_filter_frame, text="-", padding=1).grid(row=2, column=2)
entry_max_masa = ttk.Entry(grid_filter_frame, width=6, justify='center')
entry_max_masa.grid(row=2, column=3, padx=1)

sort_frame = ttk.Frame(filter_frame)
sort_frame.pack(fill="x", pady=3)
ttk.Label(sort_frame, text="Sortiraj po:", padding=1).pack(side="left")
combo_sort = ttk.Combobox(sort_frame, values=["Kotur", "Sirina", "Debljina", "Masa"], state="readonly", width=10)
combo_sort.set("Sirina") 
combo_sort.pack(side="right")

ttk.Button(filter_frame, text="Primeni filtere", command=primeni_filtere).pack(pady=(3, 1), fill="x")
ttk.Button(filter_frame, text="Resetuj filtere", command=reset_filtera).pack(pady=(1, 3), fill="x")


# Status programa - Okvir koji se širi vertikalno
status_frame = ttk.LabelFrame(kontrole_frame, text="Status Programa / Izmena", padding="3")
status_frame.pack(pady=5, fill="both", expand=True) 

# Okvir za ListBox i Skrolbar
list_frame = ttk.Frame(status_frame)
list_frame.pack(pady=3, fill="both", expand=True) 
list_frame.grid_rowconfigure(0, weight=1)
list_frame.grid_columnconfigure(0, weight=1)

# ListBox 
lista_programa = tk.Listbox(list_frame, height=6, width=35, font=("Courier", 10), justify='left', selectmode=tk.SINGLE)
lista_programa.grid(row=0, column=0, sticky="nsew")
lista_programa.bind('<<ListboxSelect>>', on_program_select) 

# Vertikalni skrolbar
scrollbar_prog = ttk.Scrollbar(list_frame, orient="vertical", command=lista_programa.yview)
scrollbar_prog.grid(row=0, column=1, sticky='ns')
lista_programa.config(yscrollcommand=scrollbar_prog.set)

# RED 1: Upravljanje Listom
upravljanje_frame = ttk.Frame(status_frame)
upravljanje_frame.pack(fill="x", pady=(2, 0)) 
btn_obrisi_program = ttk.Button(upravljanje_frame, text="🗑️ Obriši", command=obrisi_program, state=tk.DISABLED) 
btn_obrisi_program.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 1))
ttk.Button(upravljanje_frame, text="✅ Izadji iz Izmene", command=izadji_iz_izmene).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(1, 0))

# RED 2: Dodavanje/Izbacivanje (Izmena sadržaja)
izmena_frame_1 = ttk.Frame(status_frame)
izmena_frame_1.pack(fill="x", pady=2) 
btn_dodaj_u_program = ttk.Button(izmena_frame_1, text="⬇️ Dodaj Kotur", command=dodaj_u_program, state=tk.DISABLED)
btn_dodaj_u_program.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 1))
btn_izbaci_iz_program = ttk.Button(izmena_frame_1, text="⬆️ Izbaci Kotur", command=izbaci_iz_programa, state=tk.DISABLED)
btn_izbaci_iz_program.pack(side=tk.RIGHT, expand=True, fill=tk.X, padx=(1, 0))

# Napomena 
ttk.Label(status_frame, text="Napomena za selektovani program:", padding=1).pack(pady=(2, 0), fill="x") 
text_napomena = tk.Text(status_frame, height=3, width=30, font=("Arial", 9), state=tk.DISABLED)
text_napomena.pack(pady=1, fill="x") 
btn_sacuvaj_napomenu = ttk.Button(status_frame, text="💾 Sačuvaj Napomenu", command=sacuvaj_napomenu, state=tk.DISABLED)
btn_sacuvaj_napomenu.pack(pady=2, fill="x") 

# RED 3: Finalizacija
btn_finaliziraj_program = ttk.Button(status_frame, text="✅ FINALIZUJ Program", command=finaliziraj_program, state=tk.DISABLED)
btn_finaliziraj_program.pack(pady=5, fill="x") 

# RED 4: Dugmad za ŠTAMPU (Preliminarna i Finalna)
stampa_frame = ttk.Frame(status_frame)
stampa_frame.pack(fill="x", pady=(1, 5)) 
btn_stampaj_preliminarni = ttk.Button(stampa_frame, text="🖨️ PRELIMINARNA", command=stampaj_preliminarni, state=tk.DISABLED)
btn_stampaj_preliminarni.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 1))
btn_stampaj_finalni = ttk.Button(stampa_frame, text="🖨️ FINALNA", command=stampaj_finalni, state=tk.DISABLED)
btn_stampaj_finalni.pack(side=tk.RIGHT, expand=True, fill=tk.X, padx=(1, 0))


# ------------------ Desna strana: TABELE ------------------
tabele_glavni_frame = ttk.Frame(main_frame)
tabele_glavni_frame.pack(side="left", fill="both", expand=True, padx=5, pady=5)
tabele_glavni_frame.grid_rowconfigure(0, weight=1)
tabele_glavni_frame.grid_rowconfigure(1, weight=0) 
tabele_glavni_frame.grid_rowconfigure(2, weight=1)
tabele_glavni_frame.grid_columnconfigure(0, weight=1)

# GORNJI PANEL: Slobodni koturi
tabela_frame_slobodni = ttk.LabelFrame(tabele_glavni_frame, text="Raspolozivi koturi (Trenutni Prikaz)", padding="5")
tabela_frame_slobodni.grid(row=0, column=0, sticky='nsew', pady=(0, 5)) 

kolone = ('Kotur','Debljina','Sirina','Masa (t)','Kvalitet','Povrsina','Klasa','Lokacija','Narudzba ID','Stavka ID')
tree_slobodni = ttk.Treeview(tabela_frame_slobodni, columns=kolone, show='headings', selectmode='extended') 

tree_slobodni.column('Kotur', width=60, anchor="center")
tree_slobodni.column('Debljina', width=50, anchor="center")
tree_slobodni.column('Sirina', width=50, anchor="center")
tree_slobodni.column('Masa (t)', width=50, anchor="center")
tree_slobodni.column('Kvalitet', width=50, anchor="center")
tree_slobodni.column('Povrsina', width=50, anchor="center")
tree_slobodni.column('Klasa', width=30, anchor="center") 
tree_slobodni.column('Lokacija', width=120, anchor="w") 
tree_slobodni.column('Narudzba ID', width=70, anchor="center")
tree_slobodni.column('Stavka ID', width=50, anchor="center")

for col in kolone:
    tree_slobodni.heading(col, text=col)

scroll_y_slobodni = ttk.Scrollbar(tabela_frame_slobodni, orient="vertical", command=tree_slobodni.yview)
tree_slobodni.configure(yscrollcommand=scroll_y_slobodni.set)
scroll_x_slobodni = ttk.Scrollbar(tabela_frame_slobodni, orient="horizontal", command=tree_slobodni.xview)
tree_slobodni.configure(xscrollcommand=scroll_x_slobodni.set)

tree_slobodni.grid(row=0, column=0, sticky='nsew')
scroll_y_slobodni.grid(row=0, column=1, sticky='ns')
scroll_x_slobodni.grid(row=1, column=0, sticky='ew')

tabela_frame_slobodni.grid_rowconfigure(0, weight=1)
tabela_frame_slobodni.grid_columnconfigure(0, weight=1)


# DUGMAD IZMEĐU TABELA
srednji_btn_frame = ttk.Frame(tabele_glavni_frame)
srednji_btn_frame.grid(row=1, column=0, sticky='ew', pady=(5, 5)) 

btn_dodaj_u_program = ttk.Button(srednji_btn_frame, text="⬇️ Dodaj u Program (Selektovane)", command=dodaj_u_program, state=tk.DISABLED)
btn_dodaj_u_program.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))

btn_izbaci_iz_program = ttk.Button(srednji_btn_frame, text="⬆️ Vrati u Raspoložive (Selektovane)", command=izbaci_iz_programa, state=tk.DISABLED)
btn_izbaci_iz_program.pack(side=tk.RIGHT, expand=True, fill=tk.X, padx=(2, 0))


# DONJI PANEL: Koturi u programu
tabela_frame_program = ttk.LabelFrame(tabele_glavni_frame, text="Koturi u programu: Nema selektovanog programa", padding="5")
tabela_frame_program.grid(row=2, column=0, sticky='nsew')

tree_program = ttk.Treeview(tabela_frame_program, columns=kolone, show='headings', selectmode='extended') 

tree_program.column('Kotur', width=60, anchor="center")
tree_program.column('Debljina', width=50, anchor="center")
tree_program.column('Sirina', width=50, anchor="center")
tree_program.column('Masa (t)', width=50, anchor="center")
tree_program.column('Kvalitet', width=50, anchor="center")
tree_program.column('Povrsina', width=50, anchor="center")
tree_program.column('Klasa', width=30, anchor="center") 
tree_program.column('Lokacija', width=120, anchor="w") 
tree_program.column('Narudzba ID', width=70, anchor="center")
tree_program.column('Stavka ID', width=50, anchor="center")


for col in kolone:
    tree_program.heading(col, text=col)

scroll_y_program = ttk.Scrollbar(tabela_frame_program, orient="vertical", command=tree_program.yview)
tree_program.configure(yscrollcommand=scroll_y_program.set)
scroll_x_program = ttk.Scrollbar(tabela_frame_program, orient="horizontal", command=tree_program.xview)
tree_program.configure(xscrollcommand=scroll_x_program.set)

tree_program.grid(row=0, column=0, sticky='nsew')
scroll_y_program.grid(row=0, column=1, sticky='ns')
scroll_x_program.grid(row=1, column=0, sticky='ew')

tabela_frame_program.grid_rowconfigure(0, weight=1)
tabela_frame_program.grid_columnconfigure(0, weight=1)


# Inicijalni prikaz
reset_filtera()
osvezi_listu_programa()

# Pokreni GUI
root.mainloop()