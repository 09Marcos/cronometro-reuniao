"""Lê na Biblioteca On-line (wol.jw.org) o programa da reunião Vida e Ministério
das próximas semanas e grava programa.json com só os títulos e tempos das partes.

Roda toda semana pelo GitHub Actions (.github/workflows/apostila.yml).
Uso manual: python scripts/atualizar_programa.py
"""
import datetime as dt
import html
import json
import re
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

BASE = "https://wol.jw.org"
SEMANAS_A_FRENTE = 8   # quantas semanas buscar a partir da atual
SEMANAS_ATRAS = 2      # semanas passadas que continuam no arquivo
SAIDA = Path(__file__).resolve().parent.parent / "programa.json"
UA = "Mozilla/5.0 (cronometro-reuniao; atualizacao semanal)"


def baixar(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def texto(pagina):
    m = re.search(r"(?s)<article.*?</article>", pagina)
    t = m.group(0) if m else pagina
    t = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", t)
    t = re.sub(r"<(br|/p|/h\d|/li|/div)[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xa0", " ")
    return [re.sub(r"\s+", " ", l).strip() for l in t.split("\n") if l.strip()]


def norm(s):
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().upper()


def minutos(s):
    m = re.search(r"\((\d{1,2})\s*min", s, re.I)
    return int(m.group(1)) if m else None


def ler_programa(linhas):
    """Mesma leitura que o campo 'Carregar o programa da semana' do app."""
    sec, ci, cf, it, itens = None, None, None, None, []
    for linha in linhas:
        n = norm(linha)
        if "TESOUROS DA PALAVRA DE DEUS" in n and not linha[:1].isdigit():
            sec, it = "T", None; continue
        if "FACA SEU MELHOR NO MINISTERIO" in n:
            sec, it = "M", None; continue
        if "NOSSA VIDA CRISTA" in n and not linha[:1].isdigit():
            sec, it = "V", None; continue
        if "COMENTARIOS INICIAIS" in n:
            ci = minutos(linha) or 1; continue
        if "COMENTARIOS FINAIS" in n:
            cf = minutos(linha) or 3; it = None; continue
        m = re.match(r"^(\d{1,2})\s*[.)]\s*(.+)$", linha)
        if m and sec and int(m.group(1)) <= 12:
            titulo = re.sub(r"\(\s*\d{1,2}\s*min[^)]*\).*$", "", m.group(2), flags=re.I)
            titulo = re.sub(r"[“”\"]", "", titulo).strip()
            it = {"n": int(m.group(1)), "sec": sec, "title": titulo, "alvo": minutos(linha)}
            itens.append(it); continue
        if it and it["alvo"] is None:
            a = minutos(linha)
            if a is not None:
                it["alvo"] = a
    return {"items": [x for x in itens if x["title"]], "ci": ci, "cf": cf}


def semana(ano, num):
    pagina = baixar(f"{BASE}/pt/wol/meetings/r5/lp-t/{ano}/{num}")
    links = list(dict.fromkeys(re.findall(r'href="(/pt/wol/d/r5/lp-t/\d+)"', pagina)))
    for link in links:
        linhas = texto(baixar(BASE + link))
        if not any("TESOUROS DA PALAVRA DE DEUS" in norm(l) for l in linhas):
            continue
        prog = ler_programa(linhas)
        if len(prog["items"]) < 4:
            continue
        seg = dt.date.fromisocalendar(ano, num, 1)
        prog.update({
            "semana": f"{ano}-W{num:02d}",
            "inicio": seg.isoformat(),
            "fim": (seg + dt.timedelta(days=6)).isoformat(),
            "titulo": linhas[0] if linhas else "",
            "leitura": linhas[1] if len(linhas) > 1 and not linhas[1][:1].isdigit() else "",
            "fonte": BASE + link,
        })
        return prog
    return None


def main():
    hoje = dt.date.today()
    antigo = {}
    if SAIDA.exists():
        try:
            antigo = {s["semana"]: s for s in json.loads(SAIDA.read_text("utf-8")).get("semanas", [])}
        except Exception:
            antigo = {}
    novas, erros = {}, []
    for k in range(SEMANAS_A_FRENTE):
        ano, num, _ = (hoje + dt.timedelta(weeks=k)).isocalendar()
        try:
            s = semana(ano, num)
            if s:
                novas[s["semana"]] = s
            print(f"{ano}-W{num:02d}:", "ok" if s else "sem reunião Vida e Ministério")
        except Exception as e:
            erros.append(f"{ano}-W{num:02d}: {e}")
            print(f"{ano}-W{num:02d}: erro {e}", file=sys.stderr)
        time.sleep(1)
    limite = (hoje - dt.timedelta(weeks=SEMANAS_ATRAS)).isoformat()
    todas = {k: v for k, v in antigo.items() if v.get("fim", "") >= limite}
    todas.update(novas)
    if not novas and erros:
        sys.exit("Nenhuma semana lida: " + "; ".join(erros))
    sem = sorted(todas.values(), key=lambda s: s["inicio"])
    if [s for s in sem] == sorted(antigo.values(), key=lambda s: s["inicio"]):
        print("Nada mudou.")
        return
    SAIDA.write_text(json.dumps({"atualizado": hoje.isoformat(), "semanas": sem}, ensure_ascii=False, indent=1), "utf-8")
    print(f"programa.json gravado com {len(sem)} semanas.")


if __name__ == "__main__":
    main()
