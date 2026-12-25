

// CONTROL: si el usuario dice algo que Vera NO dijo, tiene que pasar.
E._anotarDicho("Hola, cómo estás hoy viernes.");
for(const t of ["poneme the thrill is gone","silencio","poneme un blues"]){
  console.log(`  control "${t}" -> ${E._esEco(t)?"MAL: se descarta":"OK: pasa"}`);
}
