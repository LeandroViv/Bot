
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# 1) UNICO arranque: _oidoOn() con candado. Solo si NO esta activo y es TU turno.
anchor = "function armarRec(){"
helper = '''// UNICO lugar que arranca el reconocimiento. Con CANDADO: si ya esta activo, no
// hace nada. Asi no se pisan los arranques (que es lo que re-pedia permiso).
function _oidoOn(){
  if(!SR || !rec || activoRec || pensando || hablando) return false;
  try{ rec.start(); activoRec=true; return true; }
  catch(e){ activoRec=false; return false; }
}

function armarRec(){'''
assert anchor in s
s=s.replace(anchor,helper,1)

# 2) onend: NO rearmar a lo loco. Solo si sigue la llamada y es TU turno.
old = '''  r.onend=()=>{
    activoRec=false;
    // El navegador corta solo cada tanto: lo rearmo mientras siga la llamada.
    if(activo && !pensando){ setTimeout(()=>{ try{ rec.start(); activoRec=true; }catch(e){} }, 250); }
  };'''
new = '''  r.onend=()=>{
    activoRec=false;
    // El navegador corta solo cada tanto. Lo rearmo SOLO si sigue la llamada y es
    // TU turno (no mientras Vera habla/piensa). Un solo lugar lo arranca.
    if(activo && !pensando && !hablando){ setTimeout(()=>{ _oidoOn(); }, 300); }
  };'''
assert old in s, "no encontre onend"
s=s.replace(old,new,1)

# 3) Los otros arranques sueltos -> _oidoOn().
s=s.replace("    try{ rec.start(); activoRec=true; }\n    catch(e){ log(\"no pude arrancar el oido del navegador: \"+e.message); rec=null; }",
            "    _oidoOn();",1)
s=s.replace('  else if(activo && !activoRec){ try{ rec.start(); activoRec=true; }catch(e){} }',
            '  else if(activo){ _oidoOn(); }',1)
s=s.replace('          try{ rec.start(); activoRec=true; }catch(e){}',
            '          _oidoOn();',1)
s=s.replace('      else if(SR){ try{ rec.start(); activoRec=true; }catch(e){} } }',
            '      else if(SR){ _oidoOn(); } }',1)
s=s.replace('  else if(SR){ try{ rec.start(); activoRec=true; }catch(e){} }',
            '  else if(SR){ _oidoOn(); }',1)

# 4) SACO getUserMedia de la charla (nada de pedir el micro aparte).
old4 = '''      if(!ES_ANDROID && !ES_WEBVIEW) _bargeInVolumenOpcional();
      return;'''
new4 = '''      return;   // NO pedimos el micro aparte: el reconocimiento ya tiene el suyo'''
assert old4 in s, "no encontre el bargeIn"
s=s.replace(old4,new4,1)

open(p,"w",encoding="utf-8").write(s)
print("un solo arranque + sin getUserMedia")
