import os
import sys
import urllib.request
from pathlib import Path

FILES = [
    ("Christmas_invitation.mp4", "1jGuc_XRQFVQQnm9Ch8cBMrSMRkosMQsu"),
    ("Driving9x16.mp4", "1n-z9WrTIebUIkFPiFLYqlaPsskOUOsqA"),
    ("Driving16x9.mp4", "1ZGj3s9c26RAzcjY3W-boIW6_1i_uJYwN"),
    ("Ex_Party_Invite9x16.mp4", "1zGVFU2OaZcLCbTZl4KU0UUydGP6Soblj"),
    ("Ex_Party_Invite16x9.mp4", "15kvz7ke2czXKKF6oOvIGbZkDBO-zYoHQ"),
    ("Friends.mp4", "1T7IM_zuuQCdrlXNU0yx54QZOsrSRPvon"),
    ("Hamburger.mp4", "1a1JMuhBY-LzlaL-mVu3_jkcq8NV-DnIZ"),
    ("Kissing_In_The_Pool9x16.mp4", "159O62BiW8ix8bsYCshh-e6TOxFWd23KL"),
    ("Kissing_In_The_Pool16x9.mp4", "1G9bkifyGZuXCQa3WviabPiZFBKzmiHtp"),
    ("Lois_Confronts_Lain9x16.mp4", "1D0W9MoNe2r7GGjq3N3QfRbClVIJekc7t"),
    ("Lois_Confronts_Lain16x9.mp4", "1VOS4eQ7srkifGqnMhYi9e4nOotNYk1wI"),
    ("Lois_Lain9x16.mp4", "1RyJ7YPENZiC1fwUL0cvWtiPXpo5Wnl0c"),
    ("Lois_Lain16x9.mp4", "1HXY_zoqZtyacvICAQHrzhM8Z78IMB27P"),
    ("Lois_Reveal9x16.mp4", "1faqP9QEKAsAlwgvp8CrwpFYykyV7wqbf"),
    ("Lois_Reveal16x9.mp4", "1_C3YzsVao89P1wNaFXPmOzH4p3RYhbBw"),
    ("Lois_and_Lain.mp4", "1GvNVP4vW5rkVb18XOZgLons9Vxe3uatA"),
    ("Max_Lois_Party9x16.mp4", "1TWC37Go4QjjQ8rSQhw5AGyXUci9hX9F2"),
    ("Max_Lois_Party16x9.mp4", "1f5K6a1emOuOKQ5mhN7HYFC5b50DIJw0v"),
    ("Pizza_Kiss9x16.mp4", "1T5XE2CjkmqeXoZjLEVsd-8zvkcyazSEo"),
    ("Pizza_Kiss16x9.mp4", "1wHWE8gA8rjPD5eWAYnh5VFr4euPA6OPS"),
    ("Superman_shirt9x16.mp4", "1KbbejKl0RMtACyGDJPvvhz45O2xrpZBP"),
    ("Superman_shirt16x9.mp4", "1PKE_TywDIbZKANNqH2z7Xz4E60NZE4hN"),
    ("YourExIsWatching.mp4", "1NEx4HOg6bXKzmrghM-pzDbpEUSWGsVnT"),
]

def download_all(dest_dir="input/campus_drivers"):
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    
    print(f"📥 Début du téléchargement de {len(FILES)} vidéos dans {dest}...")
    for idx, (filename, file_id) in enumerate(FILES, 1):
        target = dest / filename
        if target.exists() and target.stat().st_size > 1000000:
            print(f"[{idx}/{len(FILES)}] ✅ Déjà présent : {filename} ({target.stat().st_size // (1024*1024)} Mo)")
            continue
        
        url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download"
        print(f"[{idx}/{len(FILES)}] ⬇️ Téléchargement : {filename}...", end="", flush=True)
        try:
            urllib.request.urlretrieve(url, str(target))
            size_mb = target.stat().st_size / (1024 * 1024)
            print(f" Terminé ({size_mb:.1f} Mo)")
        except Exception as e:
            print(f" ❌ Erreur : {e}")

if __name__ == "__main__":
    download_all()
