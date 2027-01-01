"""Air Strings - desktopowa wersja instrumentu z pliku HTML.

Uruchomienie: python air_strings.py
Wymaga: pygame (pip install pygame)
"""
import math, random, sys
import pygame
try:
    import cv2, mediapipe as mp
except ImportError:
    cv2 = mp = None

pygame.init(); pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
W, H = 1100, 700
screen = pygame.display.set_mode((W, H), pygame.RESIZABLE)
pygame.display.set_caption('Air Strings')
clock = pygame.time.Clock()
FONT = pygame.font.SysFont('segoeui', 18); BIG = pygame.font.SysFont('segoeui', 72, bold=True)
BG, FG, MUTED, BRASS = (20,17,15), (243,235,224), (184,170,154), (230,184,115)
SCALES = {'Pentatonika':[0,2,4,7,9], 'C-dur':[0,2,4,5,7,9,11], 'a-moll':[0,2,4,5,8,9,11], 'Półtony':list(range(12)), 'Dowolna':None}
TIMBRES = {'Nylon':(0.42,3.4), 'Stal':(0.12,5.0), 'Stłumione':(0.48,0.55)}
scale_name, timbre = 'Pentatonika', 'Nylon'; strings=[]; drag=None; pluck_flash=[]; intro=True

def note_for(length):
    raw=max(60,min(2000,88/max(length,.02))); midi=69+12*math.log2(raw/440); n=round(midi); allowed=SCALES[scale_name]
    if allowed:
        n=min(range(math.floor(midi)-4, math.floor(midi)+5), key=lambda x: abs(x-midi) if x%12 in allowed else 999)
    return 440*2**((n-69)/12), ['C','C#','D','D#','E','F','F#','G','G#','A','A#','H'][n%12]+str(n//12-1)

def tone(freq, velocity=.6):
    sr=44100; damp,t60=TIMBRES[timbre]; size=max(2,int(sr/freq)); length=min(int(sr*t60*1.1), sr*5)
    line=[random.uniform(-1,1) for _ in range(size)]; out=[]; prev=0
    gain=10**(-3/(freq*t60))
    for i in range(length):
        y=line[i%size]; out.append(int(max(-32767,min(32767,y*26000*velocity))) ); line[i%size]=gain*((1-damp)*y+damp*prev); prev=y
    data=bytearray()
    for x in out: data += int(x).to_bytes(2,'little',signed=True)*2
    try: pygame.mixer.Sound(buffer=bytes(data)).play()
    except pygame.error: pass

def p(x,y): return pygame.Vector2(x,y)
def dist_to_seg(q,a,b):
    d=b-a; u=max(0,min(1,(q-a).dot(d)/(d.length_squared() or 1))); return (q-(a+d*u)).length(),u
def add_string(a,b):
    if a.distance_to(b)<45:return
    f,n=note_for(a.distance_to(b)); strings.append({'a':a,'b':b,'f':f,'n':n,'flash':0})
    tone(f,.25)
def color(f):
    t=max(0,min(1,math.log2(f/90)/3.4)); return (196+int(34*t),104+int(128*t),58+int(180*t))
def harp():
    global strings
    strings=[]; notes=[57,60,62,64,67,69,72,74]
    for i,m in enumerate(notes):
        f=440*2**((m-69)/12); L=88/f; x=W*.3+i*W*.4/7; y=H*.12+i*4
        strings.append({'a':p(x,y),'b':p(x,y+L*W),'f':f,'n':['C','C#','D','D#','E','F','F#','G','G#','A','A#','H'][m%12]+str(m//12-1),'flash':0})
def button(rect,text,active=False):
    if isinstance(rect, pygame.Vector2): rect=pygame.Rect(int(rect.x),int(rect.y),max(70, len(text)*10+20),38)
    pygame.draw.rect(screen, BRASS if active else (38,33,29),rect,border_radius=6)
    pygame.draw.rect(screen, BRASS if active else (90,80,70),rect,1,border_radius=6)
    screen.blit(FONT.render(text,True,(29,21,11) if active else FG),(rect.x+10,rect.y+9))

def camera_points(cap, hands_model):
    ok, frame=cap.read()
    if not ok: return [], frame
    frame=cv2.flip(frame,1); result=hands_model.process(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)); out=[]
    for hand in (result.multi_hand_landmarks or [])[:2]:
        lm=hand.landmark; size=math.hypot(lm[0].x-lm[9].x,lm[0].y-lm[9].y)
        pinch=math.hypot(lm[4].x-lm[8].x,lm[4].y-lm[8].y)/max(size,.01)
        out.append((p((lm[4].x+lm[8].x)/2*W,(lm[4].y+lm[8].y)/2*H),p(lm[8].x*W,lm[8].y*H),pinch))
    return out, frame

def main():
    global W,H,drag,intro,scale_name,timbre,screen
    running=True; mouse_prev=None; cap=None; hands_model=None; camera_on=False; prev_tips=[]; cam_draft=None
    while running:
        now=pygame.time.get_ticks(); screen.fill(BG)
        for e in pygame.event.get():
            if e.type==pygame.QUIT: running=False
            elif e.type==pygame.VIDEORESIZE: W,H=e.size; screen=pygame.display.set_mode((W,H),pygame.RESIZABLE)
            elif e.type==pygame.KEYDOWN and e.key==pygame.K_z and (e.mod&pygame.KMOD_CTRL):
                if strings: strings.pop()
            elif e.type==pygame.KEYDOWN and e.key==pygame.K_c and not intro and cv2 and mp:
                if camera_on: cap.release(); cap=None; camera_on=False; cam_draft=None
                else: cap=cv2.VideoCapture(0); hands_model=mp.solutions.hands.Hands(max_num_hands=2,min_detection_confidence=.55,min_tracking_confidence=.55); camera_on=True
            elif e.type==pygame.MOUSEBUTTONDOWN and e.button==1 and not intro:
                q=p(*e.pos); hit=next(((s,k) for s in strings for k in ('a','b') if q.distance_to(s[k])<18),None); drag=('grab',hit) if hit else ('new',q,q)
            elif e.type==pygame.MOUSEBUTTONUP and e.button==1 and drag:
                if drag[0]=='new': add_string(drag[1],p(*e.pos))
                drag=None
            elif e.type==pygame.MOUSEMOTION and drag and not intro:
                q=p(*e.pos)
                if drag[0]=='grab': drag[1][0][drag[1][1]]=q; drag[1][0]['f'],drag[1][0]['n']=note_for(drag[1][0]['a'].distance_to(drag[1][0]['b']))
                else: drag=(drag[0],drag[1],q)
            elif e.type==pygame.MOUSEBUTTONDOWN and e.button==1 and intro:
                intro=False; harp()
        if not intro:
            if camera_on and cap:
                points, frame=camera_points(cap,hands_model); pinches=[x[0] for x in points if x[2]<.72]
                if len(pinches)==2: cam_draft=pinches
                elif cam_draft and len(points)>=2 and all(x[2]>.95 for x in points): add_string(*cam_draft); cam_draft=None
                tips=[x[1] for x in points]
                for old,new in zip(prev_tips,tips):
                    for s in strings:
                        d0,_=dist_to_seg(old,s['a'],s['b']); d,_=dist_to_seg(new,s['a'],s['b'])
                        if d<8 and d0>8: s['flash']=now; tone(s['f'],min(1,old.distance_to(new)/70))
                prev_tips=tips
                if frame is not None:
                    frame=cv2.cvtColor(cv2.resize(frame,(240,180)),cv2.COLOR_BGR2RGB); screen.blit(pygame.surfarray.make_surface(frame.swapaxes(0,1)),(W-250,15))
            q=p(*pygame.mouse.get_pos())
            if mouse_prev and q.distance_to(mouse_prev)>8:
                for s in strings:
                    d,u=dist_to_seg(q,s['a'],s['b']); d0,u0=dist_to_seg(mouse_prev,s['a'],s['b'])
                    if d<7 and d0>7: s['flash']=now; tone(s['f'],min(1,q.distance_to(mouse_prev)/80))
            mouse_prev=q
            for s in strings:
                a,b=s['a'],s['b']; c=color(s['f']); glow=now-s['flash']<450
                pygame.draw.line(screen,tuple(min(255,x+40) for x in c),a,b,7 if glow else 3); pygame.draw.line(screen,c,a,b,2)
                pygame.draw.circle(screen,BG,a,6); pygame.draw.circle(screen,c,a,2); pygame.draw.circle(screen,BG,b,6); pygame.draw.circle(screen,c,b,2)
                screen.blit(FONT.render(s['n'],True,FG),((a.x+b.x)/2+8,(a.y+b.y)/2-18))
            if cam_draft: pygame.draw.line(screen,BRASS,cam_draft[0],cam_draft[1],2)
            button(p(14,H-52), 'Harfa'); button(p(90,H-52), 'Cofnij'); button(p(170,H-52), 'Wyczyść')
            button(p(270,H-52), 'Kamera [C]', camera_on)
        else:
            screen.blit(BIG.render('Air Strings',True,FG),(55,100)); screen.blit(FONT.render('Przeciągnij myszką, aby rozciągnąć strunę. Przejedź przez nią, żeby zagrać.',True,FG),(60,200)); button(p(60,250),'Zagraj myszką',True)
        pygame.display.flip(); clock.tick(60)
    if cap: cap.release()
    if hands_model: hands_model.close()
    pygame.quit()
if __name__=='__main__': main()
