"""
Sistema de diseño centralizado de Ronda (regla 90 / 8 / 2):
  - 90% superficies neutras limpias (claro #F3F5F8/#FFFFFF y oscuro #0B0F17/#131A26)
  -  8% identidad de marca única (Obsidiana #0F172A + Ámbar Dorado #D97706 solo en CTA principal)
  -  2% semánticos suaves (rojo suave destructivo, esmeralda discreto solo para estados)
"""

# --- Superficies neutras ---
CANVAS_BG = ("#F3F5F8", "#0B0F17")
SURFACE_BG = ("#FFFFFF", "#131A26")
SURFACE_SUBTLE = ("#F8FAFC", "#1A2232")
BORDER_SUBTLE = ("#E2E8F0", "#263244")
BORDER_STRONG = ("#CBD5E1", "#334155")

# --- Tipografía ---
TEXT_PRIMARY = ("#0F172A", "#F8FAFC")
TEXT_SECONDARY = ("#475569", "#CBD5E1")
TEXT_MUTED = ("#64748B", "#94A3B8")

# --- CTA Principal único de marca (Ámbar Dorado Ronda) ---
PRIMARY_BG = "#D97706"
PRIMARY_HOVER = "#B45309"
PRIMARY_TEXT = "#FFFFFF"

# --- Selección activa / Botón oscuro destacado (Obsidiana) ---
ACTIVE_BG = ("#0F172A", "#F8FAFC")
ACTIVE_HOVER = ("#1E293B", "#E2E8F0")
ACTIVE_TEXT = ("#FFFFFF", "#0F172A")

# --- Acento suave dorado (badges, combos, estado ocupado/atención) ---
ACCENT_SOFT_BG = ("#FEF3C7", "#3A260D")
ACCENT_SOFT_HOVER = ("#FDE68A", "#4D3211")
ACCENT_SOFT_BORDER = ("#F59E0B", "#B45309")
ACCENT_SOFT_TEXT = ("#92400E", "#FCD34D")

# --- Botones neutros (todos los controles secundarios) ---
NEUTRAL_BG = ("#F1F5F9", "#1E293B")
NEUTRAL_HOVER = ("#E2E8F0", "#334155")
NEUTRAL_BORDER = ("#CBD5E1", "#334155")
NEUTRAL_TEXT = ("#1E293B", "#F1F5F9")

# --- Destructivo suave (Quitar, Eliminar, Anular) ---
DANGER_SOFT_BG = ("#FEF2F2", "#3A161A")
DANGER_SOFT_HOVER = ("#FEE2E2", "#521E24")
DANGER_SOFT_BORDER = ("#FECACA", "#7F1D1D")
DANGER_TEXT = ("#DC2626", "#FCA5A5")
DANGER_SOLID_BG = "#DC2626"
DANGER_SOLID_HOVER = "#B91C1C"

# --- Estados positivos discretos (solo texto/badges, sin chillar) ---
SUCCESS_TEXT = ("#059669", "#34D399")
SUCCESS_SOFT_BG = ("#ECFDF5", "#0E2F23")
SUCCESS_SOFT_BORDER = ("#A7F3D0", "#065F46")
WARNING_TEXT = ("#B45309", "#FBBF24")
