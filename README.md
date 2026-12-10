# 🩺 Diagnos · People Analytics

**Del dato al diagnóstico, del diagnóstico a la acción.**

Prototipo del Caso Analista 4 (Gestión de Personas en un Entorno Global). Diagnos carga los datos de plantilla de una empresa, revisa su calidad, calcula 10 indicadores, detecta dónde se concentran los problemas, plantea hipótesis con su nivel de evidencia y propone un plan de acción priorizado.

## Archivos

| Archivo | Qué es |
|---|---|
| `app.py` | La parte visual (pantallas, gráficos, botones) |
| `motor.py` | El motor de análisis: limpieza, indicadores, búsqueda de focos, diagnóstico y plan de acción |
| `NovaLog_datos_empleados.xlsx` | Datos de demostración (empresa ficticia, 300 empleados, con errores puestos a propósito) |
| `generar_datos.py` | Script que genera los datos ficticios (sin datos reales) |
| `requirements.txt` | Librerías que necesita la app |

## Publicar la app (gratis)

1. Crea una cuenta en https://github.com y un repositorio nuevo **público** llamado `diagnos`.
2. Pulsa **Add file → Upload files**, arrastra todos los archivos de esta carpeta y pulsa **Commit changes**.
3. Entra en https://share.streamlit.io con tu cuenta de GitHub y pulsa **Create app**.
4. Elige el repositorio `diagnos`, la rama `main` y el archivo `app.py`. Pulsa **Deploy**.
5. En 2-3 minutos tendrás un enlace del tipo `https://diagnos-xxxx.streamlit.app`.

## Ejecutarla en tu ordenador (opcional)

```
pip install -r requirements.txt
streamlit run app.py
```
