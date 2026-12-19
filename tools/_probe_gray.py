import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
import pygame
pygame.init()
pygame.display.set_mode((64, 64))
p = os.path.join('resource', 'graphics', 'industries', 'farming.png')
img = pygame.image.load(p).convert_alpha()
g = pygame.transform.grayscale(img)
alphas = [img.get_at((x, y)).a for x in range(img.get_width()) for y in range(img.get_height())]
galphas = [g.get_at((x, y)).a for x in range(g.get_width()) for y in range(g.get_height())]
print('src alpha', min(alphas), max(alphas), 'gray alpha', min(galphas), max(galphas))
