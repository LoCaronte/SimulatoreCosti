import streamlit as st
import pandas as pd
import io

st.set_page_config(page_title="Simulatore Finale", layout="wide")

# --- GESTIONE STATO (SESSION STATE) ---
# Qui salviamo i dati per poter fare "Indietro" o "Reset"
if 'snapshot_mat' not in st.session_state: st.session_state.snapshot_mat = None
if 'snapshot_lav' not in st.session_state: st.session_state.snapshot_lav = None

# --- FUNZIONI DI UTILITIES ---
def converti_numero_ita(valore):
    """Legge numeri mantenendo la massima precisione."""
    s = str(valore).strip()
    if not s or pd.isna(valore) or s.lower() in ['nan', 'none']: 
        return 0.0
    if isinstance(valore, (float, int)): return float(valore)
    
    if ',' in s:
        s = s.replace('.', '') 
        s = s.replace(',', '.') 
    try:
        return float(s)
    except:
        return 0.0

def formatta_ita_export(valore):
    if pd.isna(valore): return ""
    return str(valore).replace('.', ',')

def formatta_valuta(numero):
    return f"€ {numero:,.4f}".replace(',','X').replace('.',',').replace('X','.')

# Funzioni per i Bottoni
def reset_tutto():
    """Cancella la memoria degli editor per ricaricare dal file"""
    if "ed_mat" in st.session_state: del st.session_state["ed_mat"]
    if "ed_lav" in st.session_state: del st.session_state["ed_lav"]
    # Cancelliamo anche gli snapshot
    st.session_state.snapshot_mat = None
    st.session_state.snapshot_lav = None
    st.toast("Dati ripristinati all'originale!", icon="🔄")

def salva_stato(df_mat, df_lav):
    """Salva la situazione attuale come punto di ripristino"""
    st.session_state.snapshot_mat = df_mat.copy()
    st.session_state.snapshot_lav = df_lav.copy()
    st.toast("Stato salvato! Puoi fare modifiche tranquillo.", icon="💾")

def ripristina_stato():
    """Torna all'ultimo salvataggio"""
    if st.session_state.snapshot_mat is not None:
        # Sovrascriviamo lo stato dell'editor con lo snapshot
        st.session_state["ed_mat"] = st.session_state.snapshot_mat
        st.session_state["ed_lav"] = st.session_state.snapshot_lav
        st.toast("Ripristinato all'ultimo salvataggio!", icon="↩️")
    else:
        st.error("Nessun salvataggio trovato.")

# --- APP ---

def main():
    st.title("🏭 Simulatore Costi Prodotto")
    
    # --- SIDEBAR DI CONTROLLO ---
    with st.sidebar:
        st.header("1. File Input")
        tipo_file = st.radio("Tipo File", ["Excel (.xlsx)", "CSV (testo)"])
        header_row = st.number_input("Riga Intestazione", value=3, min_value=0)
        
        if tipo_file == "CSV (testo)":
            st.markdown("---")
            separatore = st.selectbox("Separatore", [";", ","])
            sep_char = ";" if ";" in separatore else ","

        st.divider()
        st.header("2. Controlli Simulazione")
        
        # Bottoni di Azione
        col_b1, col_b2 = st.columns(2)
        if col_b1.button("💾 Fissa Stato", help="Salva i numeri attuali come punto sicuro"):
            # Nota: il salvataggio vero avviene dopo la lettura del file
            st.session_state['trigger_save'] = True
        
        if col_b2.button("↩️ Annulla", help="Torna all'ultimo stato fissato"):
            ripristina_stato()
            st.rerun() # Ricarica la pagina

        if st.button("🔄 RESET TOTALE", type="primary", help="Cancella tutto e ricarica il file originale"):
            reset_tutto()
            st.rerun()

        if st.session_state.snapshot_mat is not None:
            st.success("C'è un punto di ripristino salvato.")
        else:
            st.info("Nessun punto di ripristino.")

    # --- CARICAMENTO ---
    uploaded_file = st.file_uploader(f"Carica {tipo_file}", type=['csv', 'xlsx'])

    if uploaded_file is not None:
        try:
            # 1. LETTURA
            if tipo_file == "Excel (.xlsx)":
                df = pd.read_excel(uploaded_file, header=header_row)
            else:
                df = pd.read_csv(uploaded_file, sep=sep_char, header=header_row, dtype=str, encoding='latin1', on_bad_lines='skip')

            if len(df.columns) < 11:
                st.error("Il file ha meno di 11 colonne (serve fino alla K).")
                return

            # --- FILTRO PADRE ---
            if len(df) > 0:
                padre = df.iloc[0, 0]
                df = df.iloc[1:].reset_index(drop=True)
                st.info(f"ℹ️ Escluso Padre: **{padre}**")

            # 2. ESTRAZIONE DATI
            def safe_convert(x):
                if isinstance(x, (float, int)): return float(x)
                return converti_numero_ita(x)

            df['Descrizione'] = df.iloc[:, 0]
            df['UM'] = df.iloc[:, 2]
            
            # Caricamento
            df['val_costo'] = df.iloc[:, 5].apply(safe_convert)  # Col F
            df['val_qta_h'] = df.iloc[:, 7].apply(safe_convert)  # Col H
            df['val_tot_k'] = df.iloc[:, 10].apply(safe_convert) # Col K

            # Pulizia
            df['clean_um'] = df['UM'].astype(str).str.strip().str.lower()
            df_clean = df.dropna(subset=['Descrizione'])
            df_clean = df_clean[~df_clean['Descrizione'].astype(str).str.contains("TOT.", na=False, case=False)]
            
            # 3. SPLIT
            mask_lav = df_clean['clean_um'] == 'h.'
            
            # Materiali
            df_mat = df_clean[~mask_lav].copy()
            df_mat = df_mat[(df_mat['val_qta_h'] != 0) | (df_mat['val_costo'] != 0)]
            
            # Lavorazioni (Filtro Severo K e Costo > 0)
            df_lav = df_clean[mask_lav].copy()
            df_lav = df_lav[(df_lav['val_tot_k'] > 0.0000001) & (df_lav['val_costo'] > 0.0000001)]

            # Coefficiente Implicito Lavorazioni
            df_lav['coeff_implicito'] = df_lav['val_tot_k'] / df_lav['val_costo']

            # Totali Originali
            k_mat = df_mat['val_tot_k'].sum() 
            k_lav = df_lav['val_tot_k'].sum() 
            k_gen = k_mat + k_lav

            # --- INTERFACCIA ---
            st.divider()
            
            c1, c2, c3 = st.columns(3)
            c1.metric("Totale Materiali (K)", formatta_valuta(k_mat))
            c2.metric("Totale Lavorazioni (K)", formatta_valuta(k_lav))
            c3.metric("TOTALE ORIGINALE (K)", formatta_valuta(k_gen))

            # ---------------------------------------------------------
            st.subheader("📦 1. Componenti")
            
            view_mat = pd.DataFrame({
                "Descrizione": df_mat['Descrizione'],
                "UM": df_mat['UM'],
                "Costo Unit. (€)": df_mat['val_costo'],
                "Qtà Prevista (Col H)": df_mat['val_qta_h'],
                "Totale K (Rif.)": df_mat['val_tot_k']
            })
            
            edited_mat = st.data_editor(
                view_mat,
                column_config={
                    "Descrizione": st.column_config.TextColumn(disabled=True),
                    "UM": st.column_config.TextColumn(disabled=True, width="small"),
                    "Costo Unit. (€)": st.column_config.NumberColumn(format="%.7f"),
                    "Qtà Prevista (Col H)": st.column_config.NumberColumn(format="%.7f"),
                    "Totale K (Rif.)": st.column_config.NumberColumn(format="%.7f", disabled=True),
                },
                use_container_width=True,
                height=450,
                key="ed_mat"
            )
            
            # Ricalcolo Materiali
            sim_mat = (edited_mat['Costo Unit. (€)'] * edited_mat['Qtà Prevista (Col H)']).sum()

            # ---------------------------------------------------------
            st.subheader("⚙️ 2. Lavorazioni")
            
            view_lav = pd.DataFrame({
                "Descrizione": df_lav['Descrizione'],
                "UM": df_lav['UM'],
                "Costo Orario (€)": df_lav['val_costo'],
                "Totale Attuale (K)": df_lav['val_tot_k']
            })

            edited_lav = st.data_editor(
                view_lav,
                column_config={
                    "Descrizione": st.column_config.TextColumn(disabled=True),
                    "UM": st.column_config.TextColumn(disabled=True, width="small"),
                    "Costo Orario (€)": st.column_config.NumberColumn(format="%.7f"),
                    "Totale Attuale (K)": st.column_config.NumberColumn(format="%.7f", disabled=True),
                },
                use_container_width=True,
                height=300,
                key="ed_lav"
            )

            # --- GESTIONE SALVATAGGIO STATO ---
            # Se l'utente ha premuto "Fissa Stato" nel sidebar
            if st.session_state.get('trigger_save', False):
                salva_stato(edited_mat, edited_lav)
                st.session_state['trigger_save'] = False # Reset trigger

            # Ricalcolo Lavorazioni (Logica Inversa)
            sim_lav_series = edited_lav['Costo Orario (€)'] * df_lav['coeff_implicito']
            sim_lav = sim_lav_series.sum()

            # --- RISULTATI COMPARATI ---
            st.divider()
            
            sim_gen = sim_mat + sim_lav
            delta = sim_gen - k_gen
            delta_color = "off" if abs(delta) < 0.000001 else "inverse"

            f1, f2, f3 = st.columns(3)
            f1.metric("Simulato Materiali", formatta_valuta(sim_mat))
            f2.metric("Simulato Lavorazioni", formatta_valuta(sim_lav))
            f3.metric("TOTALE SIMULATO", formatta_valuta(sim_gen), 
                      delta=f"{delta:,.7f} €".replace('.',','), delta_color=delta_color)

            # --- EXPORT ---
            st.divider()
            
            exp_m = edited_mat.drop(columns=["Totale K (Rif.)"]).rename(columns={"Costo Unit. (€)": "Costo", "Qtà Prevista (Col H)": "Quantita"})
            exp_m["Nuovo Totale"] = exp_m["Costo"] * exp_m["Quantita"]
            
            exp_l = edited_lav.copy()
            exp_l["Costo"] = exp_l["Costo Orario (€)"]
            exp_l["Quantita"] = df_lav['coeff_implicito'] 
            exp_l["Nuovo Totale"] = exp_l["Costo"] * exp_l["Quantita"]
            exp_l = exp_l[["Descrizione", "UM", "Costo", "Quantita", "Nuovo Totale"]]
            
            df_final = pd.concat([exp_m, exp_l])
            
            for col in ['Costo', 'Quantita', 'Nuovo Totale']:
                df_final[col] = df_final[col].apply(formatta_ita_export)

            csv = df_final.to_csv(sep=';', index=False).encode('latin1')
            st.download_button("📥 Scarica CSV", csv, "simulazione_finale.csv", "text/csv")

        except Exception as e:
            st.error(f"Errore critico: {e}")

if __name__ == "__main__":
    main()