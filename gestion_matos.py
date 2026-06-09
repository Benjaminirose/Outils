import os
import sqlite3
import socket
from datetime import datetime
from flask import Flask, request, redirect, url_for, render_template_string, send_from_directory

app = Flask(__name__)
DB_NAME = "inventaire_outils.db"
QR_DIR = "static/qrcodes_outils"

# ---------------------------------------------------------
# 1. FONCTION DE RÉCUPÉRATION DE L'ADRESSE IP DU PC
# ---------------------------------------------------------
def obtenir_ip_locale():
    """Trouve l'IP locale du PC sur le réseau Wi-Fi pour que le téléphone puisse s'y connecter."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # N'envoie rien, permet juste de deviner l'IP locale configurée
        s.connect(('10.255.255.255', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

# ---------------------------------------------------------
# 2. CONFIGURATION ET INITIALISATION DE LA BASE DE DONNÉES
# ---------------------------------------------------------
def init_db():
    """Crée la base SQLite et insère le matériel de départ si vide."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Table des outils électroportatifs
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS outils (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nom TEXT NOT NULL,
            statut TEXT DEFAULT 'Au dépôt',
            dernier_utilisateur TEXT DEFAULT '-'
        )
    ''')
    
    # Table de l'historique des scans (Qui a pris quoi et quand)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS historique (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            outil_id INTEGER,
            outil_nom TEXT,
            utilisateur TEXT NOT NULL,
            action TEXT NOT NULL, -- 'Emprunt' ou 'Retour'
            date_heure TEXT NOT NULL,
            FOREIGN KEY (outil_id) REFERENCES outils(id)
        )
    ''')
    
    # Remplissage initial de test si la base est toute neuve
    cursor.execute("SELECT COUNT(*) FROM outils")
    if cursor.fetchone()[0] == 0:
        outils_depart = [
            ("Perceuse à percussion Makita",),
            ("Meuleuse d'angle Bosch Pro",),
            ("Perforateur Burineur Dewalt",),
            ("Scie circulaire Milwaukee",)
        ]
        cursor.executemany("INSERT INTO outils (nom) VALUES (?)", outils_depart)
        conn.commit()
        print("⚡ Outils initiaux ajoutés à la base de données.")
        
    conn.close()

# ---------------------------------------------------------
# 3. MOTEUR DE GÉNÉRATION DES QR CODES
# ---------------------------------------------------------
def generer_un_qr_code(outil_id, base_url):
    """Génère le QR code au format PNG pour un outil spécifique."""
    if not os.path.exists(QR_DIR):
        os.makedirs(QR_DIR)
        
    # L'URL finale que le smartphone va scanner (ex: http://192.168.1.50:5000/scan/3)
    url_outil = f"{base_url}/scan/{outil_id}"
    
    import qrcode
    qr = qrcode.QRCode(version=1, box_size=10, border=4)
    qr.add_data(url_outil)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="#1e293b", back_color="white")
    img.save(f"{QR_DIR}/outil_{outil_id}.png")

def generer_tous_les_qr_codes(base_url):
    """Regénère les QR codes pour l'intégralité des outils en BDD au démarrage."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM outils")
    for (outil_id,) in cursor.fetchall():
        generer_un_qr_code(outil_id, base_url)
    conn.close()
    print("⚡ Tous les QR codes mis à jour.")

# ---------------------------------------------------------
# 4. DESIGN DES INTERFACES (HTML/CSS INTERNÉS)
# ---------------------------------------------------------

# Style CSS global appliqué à toutes les pages (Design moderne, sombre et orange de chantier)
STYLE_CSS = """
<style>
    :root { --bg: #f8fafc; --text: #0f172a; --primary: #f97316; --card: #ffffff; }
    body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 20px; }
    max-width: 1000px; margin: 0 auto;
    .container { max-width: 900px; margin: auto; }
    h1, h2 { color: #1e293b; border-left: 5px solid var(--primary); padding-left: 10px; }
    .card { background: var(--card); border-radius: 12px; padding: 20px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); margin-bottom: 25px; }
    table { width: 100%; border-collapse: collapse; margin-top: 15px; background: white; border-radius: 8px; overflow: hidden; }
    th, td { padding: 14px; text-align: left; border-bottom: 1px solid #e2e8f0; }
    th { background: #1e293b; color: white; font-weight: 600; }
    tr:hover { background: #f1f5f9; }
    .badge { padding: 6px 12px; border-radius: 50px; font-size: 13px; font-weight: bold; display: inline-block; }
    .depot { background: #dcfce7; color: #16a34a; }
    .sorti { background: #fee2e2; color: #dc2626; }
    .btn { background: var(--primary); color: white; border: none; padding: 10px 20px; border-radius: 6px; font-weight: bold; cursor: pointer; text-decoration: none; display: inline-block; }
    .btn:hover { opacity: 0.9; }
    .form-group { margin-bottom: 15px; }
    input[type="text"] { width: 100%; padding: 12px; border: 1px solid #cbd5e1; border-radius: 6px; box-sizing: border-box; font-size: 16px; }
    .qr-link { color: var(--primary); font-weight: bold; text-decoration: none; }
</style>
"""

HTML_TABLEAU_DE_BORD = """
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Suivi du Matériel Électroportatif</title>
    """ + STYLE_CSS + """
</head>
<body>
    <div class="container">
        <h1>🛠️ Dashboard - Gestion du Parc Outils</h1>
        <p>Adresse réseau pour les scans : <strong>{{ base_url }}</strong></p>
        
        <div class="card">
            <h2>➕ Ajouter un nouvel outil au stock</h2>
            <form action="/ajouter_outil" method="POST" style="display: flex; gap: 10px; margin-top: 15px;">
                <input type="text" name="nom_outil" placeholder="Ex: Scie sauteuse Festool" required>
                <button type="submit" class="btn">Enregistrer</button>
            </form>
        </div>

        <div class="card">
            <h2>📦 État actuel du matériel</h2>
            <table>
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Désignation de l'outil</th>
                        <th>Statut actuel</th>
                        <th>Dernier détenteur</th>
                        <th>Impression QR</th>
                    </tr>
                </thead>
                <tbody>
                    {% for o in outils %}
                    <tr>
                        <td>{{ o[0] }}</td>
                        <td><strong>{{ o[1] }}</strong></td>
                        <td>
                            {% if o[2] == 'Au dépôt' %}
                                <span class="badge depot">🟢 Au dépôt</span>
                            {% else %}
                                <span class="badge sorti">🔴 Emprunté</span>
                            {% endif %}
                        </td>
                        <td>{{ o[3] }}</td>
                        <td><a class="qr-link" href="/static/qrcodes_outils/outil_{{ o[0] }}.png" target="_blank">🖼️ Ouvrir le QR</a></td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>

        <div class="card">
            <h2>📜 Historique complet des mouvements</h2>
            <table>
                <thead>
                    <tr>
                        <th>Date & Heure</th>
                        <th>Matériel</th>
                        <th>Collaborateur</th>
                        <th>Mouvement</th>
                    </tr>
                </thead>
                <tbody>
                    {% for h in historique %}
                    <tr>
                        <td>{{ h[0] }}</td>
                        <td>{{ h[1] }}</td>
                        <td>{{ h[2] }}</td>
                        <td>
                            {% if h[3] == 'Emprunt' %}
                                <strong>⚠️ Sortie (Emprunt)</strong>
                            {% else %}
                                <strong>✅ Entrée (Retour)</strong>
                            {% endif %}
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</body>
</html>
"""

HTML_SCAN_MOBILE = """
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Enregistrement Matériel</title>
    """ + STYLE_CSS + """
    <style>
        body { display: flex; align-items: center; justify-content: center; min-height: 100vh; background: #0f172a; padding: 10px; }
        .card { width: 100%; max-width: 450px; text-align: center; border-top: 8px solid var(--primary); }
        .outil-titre { font-size: 24px; font-weight: bold; margin-bottom: 5px; color: #1e293b; }
        .action-box { background: #f8fafc; border-radius: 8px; padding: 15px; margin: 20px 0; border: 1px dashed #cbd5e1; }
        .btn-submit { width: 100%; padding: 15px; font-size: 18px; margin-top: 10px; }
    </style>
</head>
<body>
    <div class="card">
        <div class="outil-titre">⚙️ {{ outil[1] }}</div>
        
        <div class="action-box">
            Statut actuel : 
            {% if outil[2] == 'Au dépôt' %}
                <span class="badge depot">Au dépôt</span>
                <p style="margin-snug: 5px; font-size: 14px; color: #64748b;">Tu es sur le point de <strong>sortir</strong> cet outil du conteneur.</p>
            {% else %}
                <span class="badge sorti">Emprunté par {{ outil[3] }}</span>
                <p style="margin-snug: 5px; font-size: 14px; color: #64748b;">Tu es sur le point de <strong>reposer</strong> cet outil au dépôt.</p>
            {% endif %}
        </div>
        
        <form action="/valider_mouvement/{{ outil[0] }}" method="POST">
            <input type="hidden" name="action_mouvement" value="{% if outil[2] == 'Au dépôt' %}Emprunt{% else %}Retour{% endif %}">
            
            <div class="form-group">
                <label style="display:block; text-align:left; margin-bottom:8px; font-weight:600; color:#475569;">Ton Prénom & Nom :</label>
                <input type="text" name="nom_utilisateur" placeholder="Ex: Jean Dupont" required autocomplete="name">
            </div>
            
            <button type="submit" class="btn btn-submit">
                {% if outil[2] == 'Au dépôt' %}🚀 Confirmer l'Emprunt{% else %}🤝 Confirmer le Retour{% endif %}
            </button>
        </form>
    </div>
</body>
</html>
"""

# ---------------------------------------------------------
# 5. LES ROUTES SERVEUR (LOGIQUE WEB)
# ---------------------------------------------------------

@app.route('/')
def index():
    """Page d'accueil PC : Regroupe l'inventaire, le formulaire d'ajout et les logs."""
    base_url = f"http://{obtenir_ip_locale()}:5000"
    
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Récupération de tous les outils
    cursor.execute("SELECT id, nom, statut, dernier_utilisateur FROM outils ORDER BY id DESC")
    outils = cursor.fetchall()
    
    # Récupération de l'historique complet
    cursor.execute("SELECT date_heure, outil_nom, utilisateur, action FROM historique ORDER BY id DESC")
    historique = cursor.fetchall()
    
    conn.close()
    return render_template_string(HTML_TABLEAU_DE_BORD, outils=outils, historique=historique, base_url=base_url)


@app.route('/ajouter_outil', methods=['POST'])
def ajouter_outil():
    """Ajoute une machine en BDD et génère instantanément son QR Code unique."""
    nom_outil = request.form.get('nom_outil')
    if nom_outil:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO outils (nom) VALUES (?)", (nom_outil,))
        nouvel_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        # Générer directement le QR code associé
        base_url = f"http://{obtenir_ip_locale()}:5000"
        generer_un_qr_code(nouvel_id, base_url)
        
    return redirect(url_for('index'))


@app.route('/scan/<int:outil_id>')
def scan_outil(outil_id):
    """Page d'atterrissage du smartphone quand le QR Code est flaché."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, nom, statut, dernier_utilisateur FROM outils WHERE id = ?", (outil_id,))
    outil = cursor.fetchone()
    conn.close()
    
    if not outil:
        return "<h2 style='text-align:center; color:red; margin-top:50px;'>❌ Code QR Inconnu ou outil supprimé !</h2>", 404
        
    return render_template_string(HTML_SCAN_MOBILE, outil=outil)


@app.route('/valider_mouvement/<int:outil_id>', methods=['POST'])
def valider_mouvement(outil_id):
    """Traite le formulaire envoyé par le téléphone, met à jour le stock et l'historique."""
    nom_utilisateur = request.form.get('nom_utilisateur').strip()
    action = request.form.get('action_mouvement') # 'Emprunt' ou 'Retour'
    date_mouvement = datetime.now().strftime("%d/%m/%Y à %H:%M")
    
    if not nom_utilisateur:
        return "Erreur : Le nom est obligatoire.", 400
        
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # 1. Récupérer le nom exact de l'outil pour l'historique (au cas où l'outil est renommé un jour)
    cursor.execute("SELECT nom FROM outils WHERE id = ?", (outil_id,))
    outil_nom = cursor.fetchone()[0]
    
    # 2. Insérer la ligne dans l'historique
    cursor.execute('''
        INSERT INTO historique (outil_id, outil_nom, utilisateur, action, date_heure) 
        VALUES (?, ?, ?, ?, ?)
    ''', (outil_id, outil_nom, nom_utilisateur, action, date_mouvement))
    
    # 3. Mettre à jour le statut global de la machine
    nouveau_statut = "Emprunté" if action == "Emprunt" else "Au dépôt"
    cursor.execute('''
        UPDATE outils 
        SET statut = ?, dernier_utilisateur = ? 
        WHERE id = ?
    ''', (nouveau_statut, nom_utilisateur, outil_id))
    
    conn.commit()
    conn.close()
    
    # Page de confirmation propre pour l'ouvrier sur son téléphone
    return f"""
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <body style="font-family:sans-serif; text-align:center; padding:50px; background:#0f172a; color:white;">
        <div style="background:white; color:#0f172a; padding:30px; border-radius:12px; max-width:400px; margin:auto; box-shadow: 0 10px 15px -3px rgba(0,0,0,0.3);">
            <h2 style="color:#16a34a;">✅ Enregistré !</h2>
            <p>L'outil <strong>{outil_nom}</strong> est marqué comme <strong>{action}é</strong>.</p>
            <p style="font-size:14px; color:#64748b;">Merci {nom_utilisateur}, tu peux fermer cette page.</p>
        </div>
    </body>
    """

# ---------------------------------------------------------
# 6. ENCLENCHEMENT DU SERVEUR
# ---------------------------------------------------------
if __name__ == '__main__':
    # Initialisation de la BDD
    init_db()
    
    # Calcul dynamique de l'adresse réseau
    ADRESSE_RESEAU = f"http://{obtenir_ip_locale()}:5000"
    print(f"\n" + "="*50)
    print(f"🚀 SERVEUR EN COURS D'EXÉCUTION")
    print(f"🔗 Depuis ton PC, ouvre : http://127.0.0.1:5000")
    print(f"📱 Depuis le Wi-Fi (Smartphones) : {ADRESSE_RESEAU}")
    print("="*50 + "\n")
    
    # Génération/Mise à jour des images QR
    generer_tous_les_qr_codes(ADRESSE_RESEAU)
    
    # Lancement de l'écoute sur le réseau local (0.0.0.0 permet aux téléphones de toucher le PC)
    app.run(host='0.0.0.0', port=5000, debug=False)