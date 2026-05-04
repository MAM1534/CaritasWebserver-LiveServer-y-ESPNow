# 🎮 Carita Esquiva — ESP32 Touch + Pygame

Videojuego en Python/Pygame controlado físicamente con los pines **Touch** del ESP32.  
Esquiva las caritas enemigas usando 4 pines como joystick táctil y un pin de escudo.

---

## 📺 Demo en video

> _Subir aquí el link al video de YouTube / Google Drive mostrando a una persona jugando._

---

## 🕹️ Controles (pines Touch ESP32)

| Pin Touch | GPIO | Acción |
|-----------|------|--------|
| T0 | 4  | ▲ Mover arriba |
| T5 | 12 | ▼ Mover abajo |
| T2 | 2  | ◄ Mover izquierda |
| T3 | 15 | ► Mover derecha |
| T4 | 13 | ★ Activar escudo (doble toque) |

### Tipos de toque
| Tipo | Descripción | Efecto |
|------|-------------|--------|
| **Single** | Toque breve suelto | Movimiento normal (+3 px) |
| **Hold** | Mantener >0.6 s | Turbo (+7 px) |
| **Double** | Dos toques rápidos | Activa escudo temporal (1 s) |

### Teclado alternativo (sin ESP32)
`W A S D` o `↑ ↓ ← →` para moverse · `E` para escudo

---

## 🔌 Hardware

- **ESP32** (cualquier variante con pines touch)
- Cable USB
- Conexión directa: tocar el pin metálico con el dedo

### Diagrama de conexión

```
ESP32
├── GPIO4  (T0)  ← dedo 1 (arriba)
├── GPIO2  (T2)  ← dedo 2 (izquierda)
├── GPIO15 (T3)  ← dedo 3 (derecha)
├── GPIO12 (T5)  ← dedo 4 (abajo)
├── GPIO13 (T4)  ← dedo 5 (escudo)
└── GPIO2  (LED interno, PWM) → brilla según puntaje
```

---

## 🛠️ Instalación

### 1. Firmware en el ESP32

**Requisitos:** VS Code + extensión [PlatformIO](https://platformio.org/)

```bash
cd firmware
# Abrir con PlatformIO en VS Code y presionar ▶ Upload
```

O con PlatformIO CLI:
```bash
cd firmware
pio run --target upload
```

> ⚠️ Si usas Arduino IDE: copia el contenido de `firmware/src/main.cpp` a un nuevo sketch.

---

### 2. Juego Pygame (Python)

**Requisitos:** Python 3.8+

```bash
cd game
pip install -r requirements.txt
python main.py
```

El juego **detecta automáticamente** el puerto serial del ESP32.  
Si no lo encuentra, puedes jugarlo con teclado igualmente.

---

## 📁 Estructura del repositorio

```
esp32-carita-game/
│
├── firmware/                    # Código para el ESP32 (PlatformIO)
│   ├── platformio.ini
│   └── src/
│       └── main.cpp             # Detección touch + PWM LED
│
├── game/                        # Juego Python/Pygame
│   ├── main.py                  # Juego principal
│   └── requirements.txt
│
└── README.md
```

---

## 🎯 Mecánica del juego

- Tu carita verde aparece al centro de la pantalla
- Caritas enemigas (rojas/naranjas) aparecen por los bordes y se dirigen hacia ti
- **Sobrevive** el mayor tiempo posible — ganas 1 punto cada 0.5 s
- Si un enemigo te toca pierdes una vida (tienes 3 ❤)
- El **escudo** (doble toque en T4) destruye al primer enemigo que te toca
- El **LED interno** del ESP32 aumenta su brillo conforme sube el puntaje (PWM)
- La dificultad aumenta cada 30 puntos (más velocidad, más frecuencia de spawn)

---

## 🔧 Protocolo Serial

El ESP32 envía JSON por Serial (115200 baud):

```json
{"pin":0,"type":"single"}
{"pin":3,"type":"hold"}
{"pin":4,"type":"double"}
{"pin":2,"type":"release"}
{"event":"ready"}
```

Python responde con comandos PWM:
```
PWM:128
PWM:255
```

---

## 📝 Notas técnicas

- El firmware usa `ledcWrite` de Arduino para PWM en el LED interno
- La detección de doble toque usa una ventana de 350 ms
- El umbral touch es 40 (ajustable en `main.cpp` → `TOUCH_THRESHOLD`)
- Si el ESP32 se desconecta el juego sigue funcionando con teclado

---

## 👨‍💻 Tecnologías

| Componente | Tecnología |
|------------|------------|
| Firmware   | C++ / Arduino (PlatformIO) |
| Juego      | Python 3 + Pygame |
| Comunicación | Serial USB (pyserial) |
| IDE        | Visual Studio Code + PlatformIO |
