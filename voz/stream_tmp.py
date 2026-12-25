
                if not ln or not ln.startswith("data:"):
                    continue
                try:
                    d = json.loads(ln[5:].strip())
                    trozo = d.get("choices",[{}])[0].get("delta",{}).get("content") or ""
                    if trozo:
                        yield trozo
                except Exception:
                    continue
    except Exception as exc:
        print(f"  [stream] fallo: {exc!r}")
