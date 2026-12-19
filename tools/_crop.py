import pygame
pygame.init()
pygame.display.set_mode((1, 1))
im = pygame.image.load(r"G:\python\Ver 1\tools\shots\04_colony.png")
for name, rect in (("_crop_level", (300, 160, 130, 70)),
                   ("_crop_detail", (890, 100, 305, 140))):
    sub = im.subsurface(pygame.Rect(rect)).copy()
    sub = pygame.transform.scale(sub, (sub.get_width() * 4, sub.get_height() * 4))
    pygame.image.save(sub, rf"G:\python\Ver 1\tools\shots\{name}.png")
