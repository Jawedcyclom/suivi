"""Releve les chiffres publics de nos comptes, sur GitHub, PC eteint. Sans IA, sans connexion, sans cookie.
Regle d'or : un chiffre pas lu reste l'ancien avec sa vraie date. Jamais un zero invente.
  BANC_CLE=... python nuage/collecte.py <dossier de sortie> [dossier de la branche donnees]
Le resultat (chiffres.bin) est chiffre : le depot est public.
Instagram ne montre rien sans autorisation officielle : la lecture part seule des que le secret INSTAGRAM_JETONS existe."""
import base64, concurrent.futures as cf, datetime as dt, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

COMPTES = {c: dict(tiktok=c, youtube=c, instagram=c) for c in ("clipfrfilm", "streamnuked", "prizeroundclips")}
NAV = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/143 Safari/537.36", "Accept-Language": "en"}
RECENT = 45 * 86400          # une video plus vieille n'est plus relue une par une
H, J = 3600, 86400


class Refus(Exception):
    """le site ne veut pas repondre a un programme : on n'insiste pas"""


# ---------- outils ----------
def cle():
    c = os.environ["BANC_CLE"].strip()
    return base64.urlsafe_b64decode(c + "=" * (-len(c) % 4))

def chiffrer(o):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    n = os.urandom(12)
    return n + AESGCM(cle()).encrypt(n, json.dumps(o, ensure_ascii=False, separators=(",", ":")).encode(), None)

def ouvrir(p, d):
    """fichier absent = premier passage. Fichier la mais illisible = erreur : ne jamais repartir de zero sur l'historique."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    p = Path(p)
    if not p.exists():
        return d
    b = p.read_bytes()
    return json.loads(AESGCM(cle()).decrypt(b[:12], b[12:], None))

def page(u, essais=3, dormir=time.sleep, ouvre=urllib.request.urlopen):
    for k in range(essais):
        try:
            with ouvre(urllib.request.Request(u, headers=NAV), timeout=25) as r:
                return r.read().decode("utf8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                raise Refus(f"refus {e.code}") from None
            if e.code == 404 or k == essais - 1:
                raise ValueError(f"erreur {e.code}") from None
        except OSError as e:
            if k == essais - 1:
                raise ValueError(f"reseau : {type(e).__name__}") from None
        dormir(2 ** k)

def nombre(s):
    """« 1.2K subscribers » -> 1200. Illisible -> None, jamais 0."""
    m = re.fullmatch(r"\s*([\d.,]+)\s*([KMB]?)\s*", str(s or ""))
    if not m:
        return 0 if str(s).strip().lower() == "no" else None
    if m[2]:
        return round(float(m[1].replace(",", "")) * {"K": 1e3, "M": 1e6, "B": 1e9}[m[2]])
    return int(re.sub(r"\D", "", m[1]))

def cle_video(u):
    m = re.search(r"/video/(\d+)|shorts/([\w-]{11})|[?&]v=([\w-]{11})|instagram\.com/(?:[\w.]+/)?(?:reel|p)/([\w-]+)", u or "")
    if not m:
        return None
    return "tiktok:" + m[1] if m[1] else "youtube:" + (m[2] or m[3]) if m[2] or m[3] else "instagram:" + m[4]

def mince(h, t):
    """garde tout sur 2 jours, un point par heure sur 10 jours, puis un par jour"""
    o, vu = [], set()
    for p in sorted(h, key=lambda p: -p[0]):
        a = t - p[0]
        c = p[0] if a < 2 * J else ("h", p[0] // H) if a < 10 * J else ("j", p[0] // J)
        if c not in vu:
            vu.add(c); o.append(p)
    return o[::-1]


# ---------- TikTok ----------
def tiktok_compte(n, lire=page):
    h = lire(f"https://www.tiktok.com/@{n}")
    g = lambda k: (lambda m: int(m[1]) if m else None)(re.search(rf'"{k}":"?(\d+)', h))
    o = dict(abo=g("followerCount"), aime=g("heartCount"), nb=g("videoCount"))
    if o["abo"] is None:
        raise Refus("page sans chiffres")
    return o

def ytdl(u, **k):
    import yt_dlp
    class Muet:
        debug = info = warning = error = staticmethod(lambda *_: None)
    return yt_dlp.YoutubeDL(dict(quiet=True, no_warnings=True, logger=Muet, socket_timeout=20, **k)).extract_info(u, download=False)

def tiktok_liste(n, extrait=ytdl):
    I = extrait(f"https://www.tiktok.com/@{n}", extract_flat=True, playlistend=60) or {}
    return [dict(u=x["url"], x=x.get("title") or "", t=x.get("timestamp"), d=x.get("duration"), v=x["view_count"], l=x.get("like_count"),
                 co=x.get("comment_count"), rp=x.get("repost_count"), sv=x.get("save_count")) for x in I.get("entries") or [] if x and x.get("url") and x.get("view_count") is not None]

def tiktok_video(u, lire=page):
    h = lire(u)
    m = re.search(r'"stats(?:V2)?":(\{"diggCount"[^}]*\})', h)
    if not m:
        raise Refus("video sans chiffres")
    s = json.loads(m[1]); g = lambda k: int(s[k]) if str(s.get(k, "")).isdigit() else None
    if g("playCount") is None:
        raise Refus("video sans vues")
    return dict(v=g("playCount"), l=g("diggCount"), co=g("commentCount"), rp=g("shareCount"), sv=g("collectCount"))


# ---------- YouTube ----------
def youtube_compte(n, lire=page):
    h = lire(f"https://www.youtube.com/@{n}")
    if "channelMetadataRenderer" not in h:
        raise Refus("page sans chiffres")
    i = re.search(r'"externalId":"(UC[\w-]{22})"', h)
    a = re.search(r'"([\d.,]+[KMB]?|No) subscribers?"', h); b = re.search(r'"([\d.,]+[KMB]?|No) videos?"', h)
    # la page existe et ne montre pas de ligne « abonnes » : YouTube la cache quand il y en a zero
    return dict(id=i[1] if i else None, abo=nombre(a[1]) if a else 0, nb=nombre(b[1]) if b else None)

def youtube_flux(i, lire=page):
    """le flux public de la chaine : 15 dernieres videos, avec leurs vues"""
    N = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
    o = []
    for e in ET.fromstring(lire(f"https://www.youtube.com/feeds/videos.xml?channel_id={i}")).findall("a:entry", N):
        s = e.find(".//m:statistics", N)
        o.append(dict(u="https://www.youtube.com/shorts/" + e.findtext("y:videoId", "", N), x=e.findtext("a:title", "", N),
                      t=dt.datetime.fromisoformat(e.findtext("a:published", "", N)).timestamp(), v=int(s.get("views")) if s is not None else None))
    return o

def youtube_video(u, lire=page):
    h = lire(u); i = cle_video(u).split(":")[1]
    m = re.search(r'"videoDetails":\{"videoId":"([\w-]{11})"', h)
    if not m or m[1] != i:
        raise Refus("video sans chiffres")
    v = re.search(r'"viewCount":"(\d+)"', h[m.start():])
    if not v:
        raise Refus("video sans vues")
    l = re.search(r'"likeCount":"(\d+)"', h) or re.search(r'"accessibilityText":"([\d,]+) likes?"', h)
    p = re.search(r'"(?:publishDate|uploadDate)":"([^"]+)"', h); d = re.search(r'"lengthSeconds":"(\d+)"', h); x = re.search(r'<meta name="title" content="([^"]*)"', h)
    o = dict(v=int(v[1]), l=int(l[1].replace(",", "")) if l else None, d=int(d[1]) if d else None, x=html.unescape(x[1]) if x else None)
    if p and "T" in p[1]:
        o["t"] = dt.datetime.fromisoformat(p[1]).timestamp()
    return o


# ---------- Instagram : voie officielle seulement ----------
def instagram(jeton, lire=page):
    b = "https://graph.instagram.com/v23.0/"; q = lambda c, **k: json.loads(lire(b + c + "?" + urllib.parse.urlencode(dict(k, access_token=jeton))))
    m = q("me", fields="username,followers_count,media_count"); o = []
    for x in q("me/media", fields="id,permalink,caption,timestamp,like_count,comments_count", limit=40).get("data", []):
        r = dict(u=x["permalink"], x=x.get("caption") or "", t=dt.datetime.strptime(x["timestamp"], "%Y-%m-%dT%H:%M:%S%z").timestamp(), l=x.get("like_count"), co=x.get("comments_count"), v=None)
        try:
            for z in q(x["id"] + "/insights", metric="views,shares,saved").get("data", []):
                r[{"views": "v", "shares": "rp", "saved": "sv"}[z["name"]]] = z["values"][0]["value"]
        except (ValueError, Refus, KeyError, IndexError):
            pass
        o.append(r)
    return dict(abo=m.get("followers_count"), nb=m.get("media_count")), o


# ---------- memoire ----------
def range_video(V, x, c, r, t, voie):
    """ajoute une lecture. Une lecture vide ou plus basse que l'historique n'efface rien."""
    k = cle_video(x.get("u"))
    if not k:
        return None
    o = V.setdefault(k, dict(u=x["u"], c=c, r=r, h=[]))
    for q in ("x", "t", "d", "l", "co", "rp", "sv"):
        if x.get(q) is not None and x[q] != "":
            o[q] = re.sub(r"\s+", " ", x[q])[:160] if q == "x" else round(x[q])
    if x.get("v") is not None:
        # les deux voies de YouTube n'avancent pas au meme pas : la plus haute est la plus fraiche
        if voie == "flux" and x["v"] < (o.get("v") or 0):
            return k
        o.update(v=x["v"], lu=t, voie=voie); o.pop("err", None)
        if o["h"] and o["h"][-1][0] == t:
            o["h"][-1] = [t, x["v"], o.get("l")]
        else:
            o["h"].append([t, x["v"], o.get("l")])
        o["h"] = mince(o["h"], t)
    return k

def tour(old, connues, jetons, t, L=None):
    """un releve complet. old = dernier resultat ; connues = [(lien, compte)] venues du PC"""
    L = L or dict(tiktok_compte=tiktok_compte, tiktok_liste=tiktok_liste, tiktok_video=tiktok_video, youtube_compte=youtube_compte, youtube_flux=youtube_flux, youtube_video=youtube_video, instagram=instagram)
    V, C = old.get("v", {}), old.get("comptes", {}); lues = set(); t = round(t)
    for u, c in connues:
        k = cle_video(u)
        if k and c in COMPTES:
            V.setdefault(k, dict(u=u, c=c, r=k.split(":")[0], h=[]))

    def compte(z):
        c, r = z; n = COMPTES[c][r]; e = []; info, vids = {}, []
        try:
            if r == "instagram":
                if not jetons.get(c):
                    return c, r, None, [], ["autorisation officielle a donner"]
                info, vids = L["instagram"](jetons[c])
            else:
                info = L[r + "_compte"](n)
        except Exception as x:
            e.append(f"compte : {str(x)[:80] or type(x).__name__}")
        try:
            if r == "tiktok":
                vids = L["tiktok_liste"](n)
            elif r == "youtube":
                i = info.get("id") or (C.get(c, {}).get(r) or {}).get("id")
                vids = L["youtube_flux"](i) if i else []
        except Exception as x:
            if not (r == "youtube" and "404" in str(x)):     # chaine sans video : pas de flux
                e.append(f"videos : {str(x)[:80] or type(x).__name__}")
        return c, r, info, vids, e

    with cf.ThreadPoolExecutor(6) as T:
        R = list(T.map(compte, [(c, r) for c in COMPTES for r in COMPTES[c]]))
    for c, r, info, vids, e in R:
        o = C.setdefault(c, {}).setdefault(r, dict(h=[])); bon = {k: v for k, v in (info or {}).items() if v is not None}
        o.update(bon); o["essai"] = t; o["err"] = "; ".join(e)
        if "abo" in bon:
            o["lu"] = t; o["h"] = mince([p for p in o["h"] if p[0] != t] + [[t, bon["abo"], o.get("aime")]], t)
        for x in vids:
            k = range_video(V, x, c, r, t, "flux" if r == "youtube" else "compte")
            if k and x.get("v") is not None and r != "youtube":
                lues.add(k)
    # chaque Short, et chaque TikTok que la liste n'a pas rendu, est relu sur sa propre page
    seules = [(k, o) for k, o in V.items() if k not in lues and o["r"] in ("youtube", "tiktok") and t - (o.get("t") or t) < RECENT]
    def une(z):
        k, o = z
        try:
            return k, L[o["r"] + "_video"](o["u"]), ""
        except Exception as x:
            return k, None, str(x)[:80] or type(x).__name__
    with cf.ThreadPoolExecutor(5) as T:
        for k, x, e in T.map(une, seules):
            if x:
                range_video(V, dict(x, u=V[k]["u"]), V[k]["c"], V[k]["r"], t, "page")
            elif V[k].get("lu") != t:
                V[k]["err"] = e
    att = [o for o in V.values() if o["r"] != "instagram" and t - (o.get("t") or t) < RECENT]
    fr = [o for o in att if o.get("lu") == t]
    S = old.get("sante", {}); S.update(t=t, lues=len(fr), attendues=len(att), tours=(S.get("tours") or 0) + 1)
    S["rates"] = 0 if fr or not att else (S.get("rates") or 0) + 1
    return dict(t=t, comptes=C, v=V, sante=S)


def main(sortie, donnees=None):
    p = Path(sortie) / "chiffres.bin"; old = ouvrir(p, {}); L = []
    if donnees:
        try:
            s = ouvrir(Path(donnees) / "vif.bin", {}).get("suivi", {}); L = [(v["u"], v["c"]) for v in s.get("v", [])] + [(q["u"], q["c"]) for q in s.get("prog", []) if q.get("t", 0) < time.time()]
        except Exception as e:
            print("liste du PC illisible :", type(e).__name__)
    d = tour(old, L, json.loads(os.environ.get("INSTAGRAM_JETONS") or "{}"), time.time())
    p.parent.mkdir(parents=True, exist_ok=True); q = p.with_suffix(".tmp"); q.write_bytes(chiffrer(d)); os.replace(q, p)
    S = d["sante"]; print(f"{S['lues']} videos lues sur {S['attendues']}")            # journal public : des nombres, aucun nom
    E = [f"{r} : {o['err']}" for c in d["comptes"].values() for r, o in c.items() if o["err"] and r != "instagram"]
    print("\n".join(sorted(set(E)))); print("erreurs video :", sorted({o["err"] for o in d["v"].values() if o.get("err")}))
    if S["rates"] >= 6:
        sys.exit("aucune video lue six fois de suite")                                    # GitHub previent par mail

if __name__ == "__main__":
    main(*sys.argv[1:3])
