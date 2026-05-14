import subprocess
import os
import sys
import json
import time
from datetime import datetime

# We will need these libraries in the chroot:
# apt install python3-pip
# pip3 install google-api-python-client google-auth google-auth-httplib2 google-auth-oauthlib

try:
    from googleapiclient.discovery import build
    from google.oauth2 import service_account
except ImportError:
    print("Error: Missing Google API libraries. Please run: pip3 install google-api-python-client google-auth")
    sys.exit(1)

# CONFIGURATION (Mirrored from Windows KITT)
SPREADSHEET_ID = '1TQNS_HQEj8DXwvp-JyNp0srlWKwDn60OmHtwBCplfnA'
SHEET_NAME = "Gestiune generala"
SERVICE_ACCOUNT_EMAIL = 'inventar-sa@inventar-340219.iam.gserviceaccount.com'
# In Linux, we'll convert the .p12 to a more standard format or use the JSON if available.
# For now, this script assumes a service_account.json exists or is created from the .p12 info.
KEY_FILE = '/etc/cb-inventory/service_account.json'

def get_cmd(cmd):
    try:
        return subprocess.check_output(cmd, shell=True, stderr=subprocess.DEVNULL).decode().strip()
    except:
        return "Unknown"

def collect_hardware():
    print("Gathering hardware information...")
    info = {}
    info['uuid'] = get_cmd("cat /sys/class/dmi/id/product_uuid")
    info['producator'] = get_cmd("cat /sys/class/dmi/id/sys_vendor")
    info['model'] = get_cmd("cat /sys/class/dmi/id/product_name")
    info['cpu'] = get_cmd("lscpu | grep 'Model name' | cut -f 2 -d ':'").strip()
    
    # RAM in GB
    try:
        mem_bytes = int(get_cmd("cat /proc/meminfo | grep MemTotal | awk '{print $2}'"))
        info['ram'] = f"{round(mem_bytes / 1024 / 1024, 2)} GB"
    except:
        info['ram'] = "Unknown"

    # Disk info
    info['disks'] = get_cmd("lsblk -d -o MODEL,SIZE,ROTA | grep -v 'loop' | grep -v 'MODEL' | awk '{print $1,$2}'").replace("\n", ", ")
    
    # OS Info
    info['os'] = get_cmd("lsb_release -ds") + " " + get_cmd("uname -m")
    
    return info

def get_user_input(hw):
    print("\n" + "="*40)
    print(" CASA BUNA - INVENTAR LINUX")
    print("="*40)
    print(f"Device: {hw['producator']} {hw['model']}")
    print(f"CPU: {hw['cpu']} | RAM: {hw['ram']}")
    print("="*40 + "\n")

    eticheta = input("Introdu codul de pe eticheta (ex: CB1234): ").upper()
    while not eticheta:
        eticheta = input("Codul este obligatoriu: ").upper()

    voluntar = input("Voluntarul care instaleaza [Enter pentru skip]: ")
    
    print("\nStatus Echipament:")
    print("1: Ready | 2: In use | 3: Needs Service | 4: Needs OS | 5: Scrap")
    status_idx = input("Selecteaza status [1]: ") or "1"
    statuses = {"1": "Ready", "2": "In use", "3": "Needs Service", "4": "Needs OS", "5": "Scrap"}
    status_val = statuses.get(status_idx, "Ready")

    print("\nPerformanta (0-5):")
    perf = input("0: Mort -> 5: Performant [5]: ") or "5"

    print("\nAspect (0-5):")
    aspect = input("0: Distrus -> 5: NOU [4]: ") or "4"

    locatie = input("\nLocatie (Casa Buna, Ferentari, Leresti, Nucsoara) [Casa Buna]: ") or "Casa Buna"
    user_target = input("Cine foloseste echipamentul? (Nume copil): ")
    comentarii = input("Comentarii tehnice: ")

    install_time = datetime.now().strftime("%d/%m/%Y %H:%M")

    # This array structure MUST match the Google Sheet columns exactly as the PS1 did
    # PS1 order: $eticheta, $UUID, $type, $producator, $model, $cpuName, $ram, $disks_info, $os, $teamViewerID,
    #            $parola_tv, "", "", "", "", $comentarii, $locatie, $user, $installed_by, $install_time,
    #            $performance_value, $status_value, $aspect_value
    
    return [
        eticheta, hw['uuid'], "Laptop" if "Laptop" in hw['model'] or "Notebook" in hw['model'] else "Desktop",
        hw['producator'], hw['model'], hw['cpu'], hw['ram'], hw['disks'], hw['os'], 
        "AnyDesk-Linux", "N/A", "", "", "", "", # AnyDesk replaces TeamViewer ID here
        comentarii, locatie, user_target, voluntar, install_time,
        perf, status_val, aspect
    ]

def upload_to_gsheets(row_data):
    if not os.path.exists(KEY_FILE):
        print(f"Error: Credentials file not found at {KEY_FILE}")
        return False

    scopes = ['https://www.googleapis.com/auth/spreadsheets']
    creds = service_account.Credentials.from_service_account_file(KEY_FILE, scopes=scopes)
    service = build('sheets', 'v4', credentials=creds)

    sheet = service.spreadsheets()
    
    # Append row
    body = { 'values': [row_data] }
    result = sheet.values().append(
        spreadsheetId=SPREADSHEET_ID,
        range=f"{SHEET_NAME}!A:W",
        valueInputOption="USER_ENTERED",
        body=body
    ).execute()

    print(f"\nSucces! Datele au fost salvate in inventar (Randul {result.get('updates').get('updatedRange')})")
    return True

if __name__ == "__main__":
    if os.geteuid() != 0:
        print("Acest script trebuie rulat cu 'sudo'.")
        sys.exit(1)

    hw_info = collect_hardware()
    final_row = get_user_input(hw_info)
    
    confirm = input("\nSalvam in Google Sheets? (Y/n): ")
    if confirm.lower() != 'n':
        upload_to_gsheets(final_row)
    else:
        print("Salvare anulata.")
