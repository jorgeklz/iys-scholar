# Gráfica de Google Scholar para el sitio de la revista

`update_chart.py` pide las métricas a SerpApi y genera `docs/scholar.svg`. GitHub Actions lo ejecuta a diario y GitHub Pages publica la imagen.

## Puesta en marcha

1. Crear una cuenta gratuita en https://serpapi.com y copiar la clave (API key).
2. Subir esta carpeta al repositorio público `jorgeklz/iys-scholar`.
3. Guardar la clave como secreto del repositorio (se pide al pegarla, no queda en ningún archivo):
   `gh secret set SERPAPI_KEY --repo jorgeklz/iys-scholar`
4. Activar GitHub Pages: Settings > Pages > rama `main`, carpeta `/docs`.
5. Ejecutar una vez el flujo: `gh workflow run update.yml --repo jorgeklz/iys-scholar`.
6. En OJS: Website > Plugins > Custom Block Manager, crear el bloque `google-scholar`, pegar `bloque_ojs.html` (modo código fuente) y activarlo en Appearance > Setup > Sidebar.

Si una actualización falla, la web sigue mostrando la última gráfica y GitHub avisa por correo.

`docs/widget.html` es la versión interactiva (lee `scholar.json`); el bloque de OJS la muestra en un `iframe`.
