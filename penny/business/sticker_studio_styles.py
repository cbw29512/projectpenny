"""Original, allowlisted vector design components for Penny's private studio.

No model-provided paths, CSS, fonts, URLs or executable markup.
Coordinates use a shared 400x400 canvas and leave transparent outer margins.
"""
PALETTES = {
    "copper": ("#713F26", "#FFF3D6", "#FFC66D"),
    "plum": ("#572D64", "#FFF1FF", "#F6B8E5"),
    "ink": ("#202D40", "#FFFFFF", "#8CE6FF"),
    "forest": ("#16483F", "#F0FFF4", "#B8E986"),
    "berry": ("#8B244E", "#FFF4F7", "#FFD07F"),
    "ocean": ("#16456D", "#F0FAFF", "#A4E7FF"),
    "midnight": ("#251F42", "#FFF6EA", "#FFB6A6"),
    "sunset": ("#833B30", "#FFF5DF", "#FCD078"),
}
SHAPES = {
    "badge": '<circle cx="200" cy="200" r="181"',
    "rounded": '<rect x="19" y="35" width="362" height="330" rx="56"',
    "shield": '<path d="M200 16 Q280 42 371 55 L371 212 Q360 319 200 384 Q40 319 29 212 L29 55 Q120 42 200 16Z"',
    "ticket": '<path d="M42 32 H358 Q380 32 380 54 V171 Q348 200 380 229 V346 Q380 368 358 368 H42 Q20 368 20 346 V229 Q52 200 20 171 V54 Q20 32 42 32Z"',
}
# All motifs are original geometric primitives drawn in a 100x100 region.
MOTIFS = {
    "chip": '<rect x="23" y="23" width="54" height="54" rx="8"/><path d="M34 12V23 M50 12V23 M66 12V23 M34 77V88 M50 77V88 M66 77V88 M12 34H23 M12 50H23 M12 66H23 M77 34H88 M77 50H88 M77 66H88"/><rect x="37" y="37" width="26" height="26" rx="3"/>',
    "bolt": '<path d="M55 8L17 56H46L40 92L83 42H54Z"/>',
    "coin": '<circle cx="50" cy="50" r="38"/><circle cx="50" cy="50" r="27"/><path d="M40 70V30H53Q70 30 70 43Q70 56 53 56H40"/>',
    "coffee": '<path d="M20 36H69V65Q69 80 45 80Q20 80 20 65Z M69 42H78Q91 42 91 54Q91 66 69 66 M12 87H81 M30 26Q20 17 30 9 M45 26Q35 17 45 9 M60 26Q50 17 60 9"/>',
    "spark": '<path d="M50 9Q54 43 91 50Q54 57 50 91Q46 57 9 50Q46 43 50 9Z M80 8V28 M70 18H90 M15 72V88 M7 80H23"/>',
    "terminal": '<rect x="9" y="20" width="82" height="60" rx="9"/><path d="M22 36L39 50L22 64 M48 64H76"/>',
    "rocket": '<path d="M39 65Q29 34 67 10Q85 48 61 71Z M39 43L20 57L24 76L39 65 M61 71L58 89L45 85L39 65 M29 78L17 92 M35 84L29 96"/><circle cx="59" cy="35" r="8"/>',
    "heart": '<path d="M50 85L15 49Q2 27 22 16Q38 7 50 25Q62 7 78 16Q98 27 85 49Z"/>',
}
FONTS = {"bold": ("sans-serif", "800"), "mono": ("monospace", "700"),
         "retro": ("serif", "700")}
