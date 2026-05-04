"""
╔══════════════════════════════════════════════════════╗
║        CARITA ESQUIVA  –  Pygame + ESP32 Touch       ║
║                                                      ║
║  Controles (pines touch):                            ║
║   T0 (GPIO4)  → Mover ARRIBA                         ║
║   T5 (GPIO12) → Mover ABAJO                          ║
║   T2 (GPIO2)  → Mover IZQUIERDA                      ║
║   T3 (GPIO15) → Mover DERECHA                        ║
║   T4 (GPIO13) → ESCUDO (toque sostenido)             ║
║                                                      ║
║  Tipos de toque:                                     ║
║   single  → movimiento normal  (+3 px)               ║
║   hold    → movimiento turbo   (+7 px)               ║
║   double  → escudo temporal    (0.8 s)               ║
╚══════════════════════════════════════════════════════╝
"""

import pygame
from pygame.locals import *
import sys
import random
import math
import threading
import serial
import serial.tools.list_ports
import json
import time

# ═══════════════════════════════════════════════════
#  CONFIGURACIÓN
# ═══════════════════════════════════════════════════
WINDOW_WIDTH   = 640
WINDOW_HEIGHT  = 640
FPS            = 60
SERIAL_BAUD    = 115200

# Colores
WHITE   = (255, 255, 255)
BLACK   = (0,   0,   0  )
BG      = (15,  15,  30 )          # fondo oscuro
GREEN   = (0,   220, 120)          # jugador
RED     = (255, 80,  80 )          # enemigos
YELLOW  = (255, 220, 50 )          # puntos
TEAL    = (0,   200, 200)          # ojos/boca jugador
ORANGE  = (255, 140, 0  )          # enemigo bravo
SHIELD  = (100, 180, 255)          # escudo
SHIELD2 = (50,  100, 255)
GRAY    = (80,  80,  100)
DARK    = (25,  25,  50 )
PURPLE  = (140, 80,  255)

# Velocidades
PLAYER_SPEED_NORMAL = 3
PLAYER_SPEED_TURBO  = 7
ENEMY_BASE_SPEED    = 1.8

# ═══════════════════════════════════════════════════
#  CLASE SERIAL HANDLER  (hilo separado)
# ═══════════════════════════════════════════════════
class ESP32Handler:
    def __init__(self):
        self.connected  = False
        self.port       = None
        self.ser        = None
        self.events     = []           # cola de eventos touch
        self._lock      = threading.Lock()
        self._running   = True
        self._thread    = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def _find_port(self):
        """Detecta automáticamente el puerto del ESP32."""
        ports = serial.tools.list_ports.comports()
        for p in ports:
            desc = (p.description or "").lower()
            if any(k in desc for k in ["cp210", "ch340", "ftdi", "esp32", "uart"]):
                return p.device
        # Si no encuentra por descripción, tomar el primero disponible
        if ports:
            return ports[0].device
        return None

    def _read_loop(self):
        while self._running:
            if not self.connected:
                port = self._find_port()
                if port:
                    try:
                        self.ser = serial.Serial(port, SERIAL_BAUD, timeout=1)
                        time.sleep(2)          # esperar reset del ESP32
                        self.port      = port
                        self.connected = True
                        print(f"[ESP32] Conectado en {port}")
                    except Exception as e:
                        print(f"[ESP32] No se pudo conectar: {e}")
                        time.sleep(3)
                else:
                    time.sleep(3)
                continue

            try:
                line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                data = json.loads(line)
                with self._lock:
                    self.events.append(data)
            except json.JSONDecodeError:
                pass
            except serial.SerialException:
                print("[ESP32] Desconectado")
                self.connected = False
                self.ser       = None

    def get_events(self):
        with self._lock:
            evs = list(self.events)
            self.events.clear()
        return evs

    def send_pwm(self, value: int):
        """Envía comando PWM al LED del ESP32."""
        if self.connected and self.ser:
            try:
                self.ser.write(f"PWM:{value}\n".encode())
            except Exception:
                pass

    def stop(self):
        self._running = False


# ═══════════════════════════════════════════════════
#  FUNCIONES DE DIBUJO
# ═══════════════════════════════════════════════════
def draw_face(surface, color, eye_color, x, y, radius, angry=False, shield=False):
    """Dibuja una carita en (x,y)."""
    # Sombra
    pygame.draw.circle(surface, DARK, (x+3, y+3), radius)
    # Cara
    pygame.draw.circle(surface, color, (x, y), radius)
    pygame.draw.circle(surface, tuple(max(0,c-40) for c in color), (x, y), radius, 2)

    if shield:
        # Escudo brillante
        pygame.draw.circle(surface, SHIELD2, (x, y), radius + 8, 3)
        pygame.draw.circle(surface, SHIELD,  (x, y), radius + 12, 2)

    # Ojos
    ex, ey = radius // 3, radius // 4
    if angry:
        # Ojos fruncidos (triángulos)
        pygame.draw.polygon(surface, eye_color, [
            (x - ex - 6, y - ey - 4),
            (x - ex + 6, y - ey - 4),
            (x - ex,     y - ey + 4)
        ])
        pygame.draw.polygon(surface, eye_color, [
            (x + ex - 6, y - ey - 4),
            (x + ex + 6, y - ey - 4),
            (x + ex,     y - ey + 4)
        ])
        # Boca enojada
        pygame.draw.arc(surface, eye_color,
                        (x - radius//2, y + 2, radius, radius//2),
                        math.pi + 0.3, -0.3, 2)
    else:
        pygame.draw.circle(surface, eye_color, (x - ex, y - ey), radius // 5)
        pygame.draw.circle(surface, eye_color, (x + ex, y - ey), radius // 5)
        # Boca feliz
        pygame.draw.arc(surface, eye_color,
                        (x - radius//2, y - radius//4, radius, radius//2),
                        math.pi + 0.3, -0.3, 2)


def draw_stars(surface, stars):
    for sx, sy, br in stars:
        pygame.draw.circle(surface, (br, br, br), (sx, sy), 1)


def score_to_pwm(score, max_score=100):
    """Mapea puntaje a valor PWM 0-255."""
    return min(255, int((score / max_score) * 255))


# ═══════════════════════════════════════════════════
#  CLASE JUGADOR
# ═══════════════════════════════════════════════════
class Player:
    RADIUS = 28

    def __init__(self):
        self.x       = WINDOW_WIDTH  // 2
        self.y       = WINDOW_HEIGHT // 2
        self.shield  = False
        self.shield_timer = 0
        self.invincible   = 0          # frames de invencibilidad tras golpe
        self.speed   = PLAYER_SPEED_NORMAL

    def move(self, dx, dy):
        self.x = max(self.RADIUS, min(WINDOW_WIDTH  - self.RADIUS, self.x + dx))
        self.y = max(self.RADIUS, min(WINDOW_HEIGHT - self.RADIUS, self.y + dy))

    def activate_shield(self):
        self.shield       = True
        self.shield_timer = FPS * 1       # 1 segundo

    def update(self):
        if self.shield_timer > 0:
            self.shield_timer -= 1
        else:
            self.shield = False
        if self.invincible > 0:
            self.invincible -= 1

    def draw(self, surface, tick):
        visible = True
        if self.invincible > 0:
            visible = (tick // 5) % 2 == 0   # parpadeo
        if visible:
            draw_face(surface, GREEN, TEAL,
                      self.x, self.y, self.RADIUS,
                      angry=False, shield=self.shield)

    def collides(self, ex, ey, er):
        dist = math.hypot(self.x - ex, self.y - ey)
        return dist < (self.RADIUS + er - 4)


# ═══════════════════════════════════════════════════
#  CLASE ENEMIGO
# ═══════════════════════════════════════════════════
class Enemy:
    def __init__(self, level):
        self.radius  = random.randint(18, 28)
        # Aparece en borde aleatorio
        side = random.randint(0, 3)
        if side == 0: self.x, self.y = random.randint(0, WINDOW_WIDTH), -self.radius
        elif side == 1: self.x, self.y = WINDOW_WIDTH + self.radius, random.randint(0, WINDOW_HEIGHT)
        elif side == 2: self.x, self.y = random.randint(0, WINDOW_WIDTH), WINDOW_HEIGHT + self.radius
        else:           self.x, self.y = -self.radius, random.randint(0, WINDOW_HEIGHT)

        spd  = ENEMY_BASE_SPEED + level * 0.15 + random.uniform(0, 1)
        angle= math.atan2(WINDOW_HEIGHT//2 - self.y, WINDOW_WIDTH//2 - self.x)
        angle += random.uniform(-0.6, 0.6)
        self.vx = math.cos(angle) * spd
        self.vy = math.sin(angle) * spd
        self.angry  = level > 3
        self.color  = ORANGE if self.angry else RED

    def update(self):
        self.x += self.vx
        self.y += self.vy

    def off_screen(self):
        pad = self.radius + 20
        return (self.x < -pad or self.x > WINDOW_WIDTH + pad or
                self.y < -pad or self.y > WINDOW_HEIGHT + pad)

    def draw(self, surface):
        draw_face(surface, self.color, BLACK,
                  int(self.x), int(self.y), self.radius,
                  angry=self.angry)


# ═══════════════════════════════════════════════════
#  PANTALLAS
# ═══════════════════════════════════════════════════
def draw_hud(surface, font_sm, font_lg, score, lives, level, shield_ready, esp_connected):
    # Fondo HUD
    pygame.draw.rect(surface, DARK, (0, 0, WINDOW_WIDTH, 44))
    pygame.draw.line(surface, PURPLE, (0, 44), (WINDOW_WIDTH, 44), 1)

    score_txt = font_lg.render(f"SCORE  {score:04d}", True, YELLOW)
    lives_txt = font_sm.render(f"♥ x{lives}", True, RED)
    level_txt = font_sm.render(f"NIVEL {level}", True, TEAL)
    esp_txt   = font_sm.render("ESP32 ✓" if esp_connected else "ESP32 ✗", True,
                                GREEN if esp_connected else GRAY)

    surface.blit(score_txt, (10, 8))
    surface.blit(lives_txt, (WINDOW_WIDTH//2 - 30, 12))
    surface.blit(level_txt, (WINDOW_WIDTH - 130, 12))
    surface.blit(esp_txt,   (WINDOW_WIDTH - 130, 26))

    # Indicador escudo
    sc = font_sm.render("ESCUDO ●" if shield_ready else "escudo ○", True,
                         SHIELD if shield_ready else GRAY)
    surface.blit(sc, (WINDOW_WIDTH//2 + 20, 12))


def screen_title(surface, font_title, font_sm, tick):
    surface.fill(BG)
    # Título
    t1 = font_title.render("CARITA", True, GREEN)
    t2 = font_title.render("ESQUIVA", True, YELLOW)
    surface.blit(t1, (WINDOW_WIDTH//2 - t1.get_width()//2, 120))
    surface.blit(t2, (WINDOW_WIDTH//2 - t2.get_width()//2, 190))

    # Caritas decorativas
    for i, (cx, cy, col) in enumerate([(120,300,RED),(320,340,ORANGE),(520,300,RED)]):
        off = math.sin(tick*0.05 + i) * 12
        draw_face(surface, col, BLACK, cx, int(cy+off), 30, angry=True)

    instructions = [
        "T0 (GPIO 4)  →  ▲ ARRIBA",
        "T5 (GPIO 12) →  ▼ ABAJO",
        "T2 (GPIO 2)  →  ◄ IZQUIERDA",
        "T3 (GPIO 15) →  ► DERECHA",
        "T4 (GPIO 13) →  ★ ESCUDO (doble toque)",
        "",
        "Teclado: WASD / Flechas  |  E = escudo",
        "",
        "Presiona ESPACIO / toca cualquier pin para iniciar",
    ]
    for i, line in enumerate(instructions):
        col = TEAL if "GPIO" in line else WHITE if line else BG
        txt = font_sm.render(line, True, col)
        surface.blit(txt, (WINDOW_WIDTH//2 - txt.get_width()//2, 420 + i*24))


def screen_gameover(surface, font_title, font_sm, score, hi_score):
    surface.fill(BG)
    go = font_title.render("GAME OVER", True, RED)
    surface.blit(go, (WINDOW_WIDTH//2 - go.get_width()//2, 180))
    sc = font_sm.render(f"Puntaje: {score}   Record: {hi_score}", True, YELLOW)
    surface.blit(sc, (WINDOW_WIDTH//2 - sc.get_width()//2, 300))
    rt = font_sm.render("ESPACIO para reiniciar", True, WHITE)
    surface.blit(rt, (WINDOW_WIDTH//2 - rt.get_width()//2, 380))

    # Carita triste
    draw_face(surface, GREEN, TEAL, WINDOW_WIDTH//2, 460, 36, angry=False)
    # Tachón
    pygame.draw.line(surface, RED, (WINDOW_WIDTH//2-36, 424), (WINDOW_WIDTH//2+36, 496), 4)
    pygame.draw.line(surface, RED, (WINDOW_WIDTH//2+36, 424), (WINDOW_WIDTH//2-36, 496), 4)


# ═══════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════
def main():
    pygame.init()
    pygame.display.set_caption("Carita Esquiva – ESP32 Touch")
    screen  = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
    clock   = pygame.time.Clock()

    try:
        font_title = pygame.font.SysFont("consolas", 64, bold=True)
        font_lg    = pygame.font.SysFont("consolas", 22, bold=True)
        font_sm    = pygame.font.SysFont("consolas", 16)
    except Exception:
        font_title = pygame.font.Font(None, 64)
        font_lg    = pygame.font.Font(None, 28)
        font_sm    = pygame.font.Font(None, 20)

    # Estrellas de fondo
    stars = [(random.randint(0,WINDOW_WIDTH), random.randint(0,WINDOW_HEIGHT),
              random.randint(50,180)) for _ in range(80)]

    # ESP32
    esp = ESP32Handler()

    # Estado del juego
    STATE_TITLE    = "title"
    STATE_PLAYING  = "playing"
    STATE_GAMEOVER = "gameover"
    state    = STATE_TITLE
    hi_score = 0

    # Variables de juego (se reinician en reset)
    player   = Player()
    enemies  = []
    score    = 0
    lives    = 3
    level    = 1
    tick     = 0
    spawn_cd = 60          # frames entre spawns
    spawn_t  = 0
    score_cd = 0           # frames entre puntos automáticos

    # Movimiento por tecla/touch activo
    move_flags = {"up":False,"down":False,"left":False,"right":False}
    turbo      = False

    def reset_game():
        nonlocal player, enemies, score, lives, level, spawn_cd, spawn_t, score_cd
        player   = Player()
        enemies  = []
        score    = 0
        lives    = 3
        level    = 1
        spawn_cd = 60
        spawn_t  = 0
        score_cd = 0
        move_flags.update({"up":False,"down":False,"left":False,"right":False})

    # ── Bucle principal ──────────────────────────────
    while True:
        tick += 1
        dt    = clock.tick(FPS)

        # ── Eventos Pygame ───────────────────────────
        for event in pygame.event.get():
            if event.type == QUIT:
                esp.stop()
                pygame.quit()
                sys.exit()

            if event.type == KEYDOWN:
                if event.key == K_ESCAPE:
                    esp.stop(); pygame.quit(); sys.exit()
                if state == STATE_TITLE and event.key == K_SPACE:
                    reset_game(); state = STATE_PLAYING
                if state == STATE_GAMEOVER and event.key == K_SPACE:
                    reset_game(); state = STATE_PLAYING
                if state == STATE_PLAYING:
                    if event.key in (K_UP,    K_w): move_flags["up"]    = True
                    if event.key in (K_DOWN,  K_s): move_flags["down"]  = True
                    if event.key in (K_LEFT,  K_a): move_flags["left"]  = True
                    if event.key in (K_RIGHT, K_d): move_flags["right"] = True
                    if event.key == K_e: player.activate_shield()

            if event.type == KEYUP:
                if event.key in (K_UP,    K_w): move_flags["up"]    = False
                if event.key in (K_DOWN,  K_s): move_flags["down"]  = False
                if event.key in (K_LEFT,  K_a): move_flags["left"]  = False
                if event.key in (K_RIGHT, K_d): move_flags["right"] = False

        # ── Eventos ESP32 ────────────────────────────
        for ev in esp.get_events():
            pin  = ev.get("pin",  -1)
            etype= ev.get("type", "")

            if state == STATE_TITLE:
                reset_game(); state = STATE_PLAYING; break
            if state == STATE_GAMEOVER and etype == "single":
                reset_game(); state = STATE_PLAYING; break

            if state == STATE_PLAYING:
                # T0 (pin 0) → ARRIBA
                if pin == 0:
                    turbo = (etype == "hold")
                    move_flags["up"]   = etype in ("single","hold")
                    if etype == "release": move_flags["up"] = False

                # T5 (pin 5) → ABAJO
                elif pin == 5:
                    turbo = (etype == "hold")
                    move_flags["down"] = etype in ("single","hold")
                    if etype == "release": move_flags["down"] = False

                # T2 (pin 2) → IZQUIERDA
                elif pin == 2:
                    turbo = (etype == "hold")
                    move_flags["left"] = etype in ("single","hold")
                    if etype == "release": move_flags["left"] = False

                # T3 (pin 3) → DERECHA
                elif pin == 3:
                    turbo = (etype == "hold")
                    move_flags["right"]= etype in ("single","hold")
                    if etype == "release": move_flags["right"] = False

                # T4 (pin 4) → ESCUDO (doble toque activa)
                elif pin == 4:
                    if etype == "double":
                        player.activate_shield()

        # ════════════════════════════════════════════
        #  LÓGICA DE JUEGO
        # ════════════════════════════════════════════
        if state == STATE_PLAYING:
            spd = PLAYER_SPEED_TURBO if turbo else PLAYER_SPEED_NORMAL
            dx = dy = 0
            if move_flags["up"]:    dy -= spd
            if move_flags["down"]:  dy += spd
            if move_flags["left"]:  dx -= spd
            if move_flags["right"]: dx += spd
            # Diagonal normalizada
            if dx and dy:
                dx = int(dx * 0.707)
                dy = int(dy * 0.707)
            player.move(dx, dy)
            player.update()

            # Spawn enemigos
            spawn_t += 1
            if spawn_t >= spawn_cd:
                spawn_t = 0
                enemies.append(Enemy(level))
                # Más rápido a mayor nivel
                spawn_cd = max(20, 60 - level * 4)

            # Actualizar enemigos
            for e in enemies:
                e.update()
            enemies = [e for e in enemies if not e.off_screen()]

            # Colisiones
            if player.invincible == 0:
                for e in list(enemies):
                    if player.collides(e.x, e.y, e.radius):
                        if player.shield:
                            enemies.remove(e)        # escudo destruye al enemigo
                            score += 5
                        else:
                            enemies.remove(e)
                            lives -= 1
                            player.invincible = FPS   # 1 s invencible
                            if lives <= 0:
                                hi_score = max(hi_score, score)
                                state = STATE_GAMEOVER

            # Puntos automáticos por sobrevivir
            score_cd += 1
            if score_cd >= 30:
                score_cd = 0
                score   += 1
                level    = 1 + score // 30

            # Enviar PWM al ESP32 según puntaje
            if tick % 30 == 0:
                esp.send_pwm(score_to_pwm(score, max_score=150))

        # ════════════════════════════════════════════
        #  RENDER
        # ════════════════════════════════════════════
        screen.fill(BG)
        draw_stars(screen, stars)

        if state == STATE_TITLE:
            screen_title(screen, font_title, font_sm, tick)

        elif state == STATE_PLAYING:
            for e in enemies:
                e.draw(screen)
            player.draw(screen, tick)
            draw_hud(screen, font_sm, font_lg, score, lives, level,
                     player.shield, esp.connected)

            # Feedback turbo
            if turbo:
                t = font_sm.render("⚡ TURBO", True, YELLOW)
                screen.blit(t, (10, 50))

        elif state == STATE_GAMEOVER:
            screen_gameover(screen, font_title, font_sm, score, hi_score)

        pygame.display.flip()

    esp.stop()


if __name__ == "__main__":
    main()
