"""Build an independent apartment from a local licensed VX Ace project.

Never upload donor scripts/data, never mutate source. Uses the donor project's
existing Marshal editing tool; only original Imago assets are generated.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys
import tempfile
import zipfile
import zlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from probes.genesis.map_contract import ROOMS,EVENTS,OX,OY,WIDTH,HEIGHT,floor_cells,PERIOD_ROOMS,PERIOD_EVENTS,PERIOD_HEIGHT
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations

def png(w,h,pixel):
    def chunk(k,d):return struct.pack(">I",len(d))+k+d+struct.pack(">I",zlib.crc32(k+d)&0xffffffff)
    raw=b"".join(b"\0"+bytes(c for x in range(w) for c in pixel(x,y)) for y in range(h))
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,6,0,0,0))+chunk(b"IDAT",zlib.compress(raw,9))+chunk(b"IEND",b"")
def assets(*, period=False, furniture_frames=None):
    from probes.genesis import period_art
    def tiles(x,y):
        tx,ty=x//32,y//32;u,v=x%32,y%32
        if ty==0 and tx==0:return (105+(v//8%2)*8,83,65,255)
        if ty==0 and tx==1:return (65+(u//8%2)*8,74,82,255)
        n=ty*8+tx
        if period:
            art=period_art.tile_pixel(n,u,v)
            if art is not None:return art
        if n==7:return (36,41,39,255)
        if n==8:
            return (117,115,105,255) if v>=25 else (198,193,174,255) if v>2 else (220,216,197,255)
        zone={9:2,10:3,11:4,12:5}.get(n,n)
        grain=((u*17+v*29+u*v*3)%9)-4
        if zone in (2,5):
            base=(158,137,109) if zone==2 else (181,167,137)
            if u%8==0 or (v+(u//8%2)*16)%32==0:return (121,103,84,255)
        elif zone==3:
            base=(157,158,149)
            if u==0 or v==0:return (115,117,110,255)
            if (u*7+v*11)%19==0:return (99,105,99,255)
        elif zone==4:
            base=(195,195,178) if (u//16+v//16)%2==0 else (165,178,164)
            if u%16==0 or v%16==0:return (132,143,134,255)
        else:return (0,0,0,0)
        return (*(max(0,min(255,c+grain)) for c in base),255)
    yield "Graphics/Tilesets/ImagoFloor.png",png(256,512,tiles)
    if period:yield "Graphics/Tilesets/ImagoCollision.png",png(256,512,lambda x,y:(0,0,0,0))
    def skin(x,y):
        if x<64 and y<64:return (25,39,66,255)
        if x<64:return (29,44,72,255)
        if x<128 and y<64:return (170,192,220,255) if x%64 in (0,1,62,63) or y in (0,1,62,63) else (45,69,102,255)
        if x<96 and y<96:return (95,131,180,200)
        return (245,245,245,255)
    yield "Graphics/System/Window.png",png(128,128,skin)
    # Stock Spriteset_Map creates a shadow sprite even without vehicles.
    yield "Graphics/System/Shadow.png",png(32,32,lambda x,y:(0,0,0,0))
    yield "Graphics/System/Balloon.png",png(256,320,lambda x,y:(0,0,0,0))
    yield "Graphics/System/IconSet.png",png(384,384,lambda x,y:(0,0,0,0))
    colors={"Desk":(125,94,68),"Bookshelf":(111,82,60),"Sofa":(111,133,113),"Radio":(116,79,53),"Counter":(195,194,177),"Stove":(205,200,180),"Toilet":(221,220,208),"Sink":(213,213,200),"Typewriter":(61,63,61),"Thermos":(180,100,64),"GlassJug":(124,178,178),"GlassJugTilted":(124,178,178),"Glass":(181,213,218),"GallonJug":(219,211,183),"PersonJug":(167,108,172),"Stairs":(111,113,107),"StairsDown":(111,113,107),"StairsUp":(111,113,107),"Elevator":(148,150,147),"WaterDispenser":(120,158,181),**{a+b:c for a,c in (("Resident",(95,165,193)),("Person",(167,108,172))) for b in ("Eating","Drinking","Refilling")},"Wristwatch":(145,151,156),"WaterBottle":(88,168,201),"FoodPacket":(204,172,95),"PersonCrouched":(167,108,172),"PersonSeated":(167,108,172),"PersonLying":(167,108,172),"ResidentCarrying":(95,165,193),"Crate":(153,105,61),"ResidentCrouched":(95,165,193),"ResidentSeated":(95,165,193),"ResidentLying":(95,165,193),"BookRaised":(174,67,52),"Chair":(133,95,65),"Resident":(95,165,193),"Person":(167,108,172),"Door":(158,103,59),"DoorOpen":(96,66,43),
            "Book":(174,67,52),"Bed":(113,158,190),"Table":(143,105,70),"Computer":(86,144,112)}
    if period:colors.update(SideDoor=(117,82,53),SideDoorOpen=(117,82,53))
    for name,rgb in colors.items():
        cell_width=({"Bed":64,"Desk":64,"Counter":68,"ResidentLying":64,"Table":40}.get(name,32)
                    if period else 32)
        def pix(x,y):
            u,v=x%32,y%32
            if period and name in ("Resident","Person"):
                return period_art.resident_pixel(u,v,y//32,x//32,name=="Person")
            if period and name=="ResidentLying":return period_art.resident_lying_pixel(x%cell_width,v)
            if period and name=="Bed":return period_art.bed_pixel(x%cell_width,v)
            if period and name=="Sofa":return period_art.sofa_pixel(u,v)
            if period and name=="ResidentSeated":return period_art.resident_seated_pixel(u,v)
            if period and name=="Table":return period_art.table_pixel(x%cell_width,v)
            if period and name=="Chair":return period_art.chair_pixel(u,v)
            if period and name in ("Stove","Toilet","Sink"):return period_art.utility_pixel(name,u,v)
            if period and name in ("SideDoor","SideDoorOpen"):
                if 12<=u<20 and (name=="SideDoor" or v<4 or v>=27):
                    c=(82,56,40) if u in (12,19) else (187,156,101) if u==17 and v in (14,15) else rgb
                    return (*c,255)
                return (0,0,0,0)
            if period and name=="Desk":
                u=x%cell_width
                if 7<=u<57 and 10<=v<24:
                    return (155,112,72,255) if v<19 else (104,73,54,255)
                if (8<=u<13 or 51<=u<56) and 24<=v<30:return (89,62,47,255)
                return (0,0,0,0)
            if period and name=="Counter":
                return period_art.counter_pixel(x%cell_width,v)
            if name.endswith(("Eating","Drinking","Refilling")):
                phase=x//32
                if 9<=u<23 and 3<=v<15:return (224,181,137,255)
                item_y=14+phase*3
                if 18<=u<25 and item_y<=v<item_y+8:return (204,172,95,255) if name.endswith("Eating") else (88,168,201,255)
                if 16<=u<24 and item_y+6<=v<item_y+9:return (224,181,137,255)
                if 6<=u<26 and 15<=v<28:return (*rgb,255)
            elif name=="GlassJugTilted":
                if 5<=u<8 and 12<=v<30 or 24<=u<27 and 12<=v<30 or 5<=u<27 and 26<=v<29:return (87,88,87,255)
                # A distinct inclined glass silhouette supported by the same cradle.
                if 6<=v<24 and 5+(v-6)//2<=u<18+(v-6)//2:return (153,205,205,235)
                if 4<=v<8 and 8<=u<15:return (163,179,174,255)
            elif name=="GlassJug":
                if 5<=u<8 and 12<=v<30 or 24<=u<27 and 12<=v<30 or 5<=u<27 and 26<=v<29:return (87,88,87,255)
                if 9<=u<23 and 5<=v<24:return (153,205,205,235) if 12<=v else (192,223,222,220)
                if 13<=u<19 and 2<=v<6:return (163,179,174,255)
            elif name=="Thermos":
                if 11<=u<21 and 11<=v<16:return (231,218,181,255)
                if 10<=u<22 and 16<=v<30:return (*rgb,255)
            elif name=="Typewriter":
                if 7<=u<25 and 5<=v<15:return (227,220,198,255)
                if 4<=u<28 and 15<=v<28:return (188,183,170,255) if v>19 and u%4<2 and v%3<2 else (*rgb,255)
            elif name=="Glass":
                if 12<=u<21 and 20<=v<29:return (*rgb,220)
            elif name=="GallonJug":
                if 11<=u<19 and 10<=v<15:return (111,112,103,255)
                if 7<=u<25 and 15<=v<29:return (*rgb,255)
            elif name=="PersonJug":
                if 9<=u<23 and 3<=v<15:return (224,181,137,255)
                if 6<=u<26 and 15<=v<25:return (*rgb,255)
                if 18<=u<29 and 20<=v<29:return (219,211,183,255)
                if 9<=u<15 and 25<=v<30 or 17<=u<23 and 25<=v<30:return (64,76,92,255)
            elif name in ("Stairs","StairsDown","StairsUp"):
                if name=="Stairs":
                    if 4<=u<28 and 5<=v<31:return (174,174,162,255) if v%5<2 else (*rgb,255)
                else:
                    # Entire graphic fits one 32x32 tile. Descending treads
                    # darken towards the far edge; ascending treads brighten.
                    step=v//5 if name=="StairsUp" else (31-v)//5
                    shade=91+step*12
                    if u in (0,1,30,31):return (83,85,78,255)
                    if v%5==0:return (min(220,shade+45),min(220,shade+45),min(220,shade+37),255)
                    return (shade,shade,max(0,shade-5),255)
            elif name=="Elevator":
                if u in (0,1,30,31) or v in (0,1,30,31):return (84,88,83,255)
                if u in (15,16):return (73,76,73,255)
                if 19<=u<27 and 8<=v<15:return (230,219,187,255) if v%3 else (123,120,105,255)
                return (145+u%4,149+u%4,145+u%4,255)
            elif name=="WaterDispenser":
                if 8<=u<24 and 3<=v<29:return (84,115,140,255) if 12<=u<20 and 15<=v<22 else (*rgb,255)
            elif name=="Wristwatch":
                if 14<=u<18 and 16<=v<30:return (*rgb,255)
                if 11<=u<21 and 20<=v<26:return (224,227,232,255)
            elif name=="WaterBottle":
                if 13<=u<19 and 12<=v<16:return (220,225,230,255)
                if 10<=u<22 and 16<=v<30:return (*rgb,255)
            elif name=="FoodPacket":
                if 9<=u<23 and 20<=v<30:return (*rgb,255)
            elif name=="ResidentCarrying":
                if 5<=u<27 and 15<=v<30:
                    if 8<=u<24 and 17<=v<27:return (153,105,61,255)
                    return (*rgb,255)
                if 9<=u<23 and 3<=v<15:return (224,181,137,255)
            elif name=="Crate":
                if 4<=u<28 and 10<=v<29:
                    return (111,72,39,255) if u in (4,5,26,27) or v in (10,11,27,28) else (*rgb,255)
            elif name in ("Resident","Person"):
                if 9<=u<23 and 3<=v<15:return (224,181,137,255)
                if 6<=u<26 and 15<=v<25:return (*rgb,255)
                phase=(x//32)-1
                if 9<=u<15 and 25<=v<29+phase or 17<=u<23 and 25<=v<29-phase:return (64,76,92,255)
            elif name in ("ResidentCrouched","PersonCrouched"):
                if 9<=u<23 and 12<=v<22:return (224,181,137,255)
                if 6<=u<26 and 22<=v<30:return (*rgb,255)
            elif name in ("ResidentSeated","PersonSeated"):
                if 10<=u<22 and 7<=v<17:return (224,181,137,255)
                if 9<=u<23 and 17<=v<25:return (*rgb,255)
                if 9<=u<15 and 25<=v<30 or 18<=u<24 and 25<=v<30:return (*rgb,255)
            elif name in ("ResidentLying","PersonLying"):
                if 3<=u<12 and 20<=v<30:return (224,181,137,255)
                if 12<=u<29 and 20<=v<30:return (*rgb,255)
            elif name=="Table":
                if 2<=u<30 and 8<=v<15 or (3<=u<7 or 25<=u<29) and 15<=v<30:return (*rgb,255)
            elif name=="Chair":
                if 8<=u<24 and 6<=v<19 or 5<=u<27 and 19<=v<23 or (6<=u<10 or 22<=u<26) and 23<=v<30:return (*rgb,255)
            elif name=="BookRaised":
                if 9<=u<23 and 3<=v<12:return (*rgb,255)
            elif name=="Door":
                if 2<=u<30:
                    if u in (2,3,28,29) or v in (0,1):return (81,77,65,255)
                    if 23<=u<26 and 18<=v<21:return (195,171,107,255)
                    return (127+(u//5)%3*3,111,84,255)
            elif name=="Desk":
                if 2<=u<30 and 8<=v<18:return (135,101,73,255) if v<15 else (95,71,53,255)
                if (4<=u<8 or 24<=u<28) and 18<=v<30:return (95,71,53,255)
            elif name=="Bookshelf":
                if 5<=u<27 and 1<=v<31:
                    if u<8 or u>=24 or v%10<2:return (93,70,54,255)
                    return ((131,80,63),(103,121,103),(188,170,126),(83,101,120))[(u//4+v//10)%4]+(255,)
            elif name=="Sofa":
                if 3<=u<29 and 7<=v<29:
                    if u<7 or u>=25 or v<11:return (82,101,84,255)
                    return (122+(v%3)*3,142,119,255)
            elif name=="Radio":
                if 4<=u<28 and 12<=v<28:
                    if 7<=u<19 and 15<=v<25:return (75+(u%2)*15,70,58,255)
                    if 21<=u<25 and 19<=v<23:return (210,199,155,255)
                    return (*rgb,255)
            elif name=="Counter":
                if 2<=u<30 and 9<=v<30:
                    if 9<=u<23 and 11<=v<18:return (119,134,132,255)
                    if v>20 and u%14==0:return (105,108,97,255)
                    return (*rgb,255)
            elif name=="Stove":
                if 3<=u<29 and 9<=v<30:
                    if v<22 and ((u-9)%12)**2+((v-11)%6)**2<15:return (68,70,65,255)
                    if 8<=u<24 and 24<=v<28:return (93,93,83,255)
                    return (*rgb,255)
            elif name=="Toilet":
                if 8<=u<24 and 6<=v<15:return (*rgb,255)
                if (u-16)**2+(v-22)**2<83:return (152,162,155,255) if (u-16)**2+(v-22)**2<30 else (*rgb,255)
            elif name=="Sink":
                if 4<=u<28 and 10<=v<24:return (144,158,151,255) if 8<=u<24 and 13<=v<21 else (*rgb,255)
                if 12<=u<20 and 24<=v<30:return (*rgb,255)
            elif name=="DoorOpen":
                if 3<=u<9 and 0<=v<32:return (*rgb,255)
            elif 4<=u<28 and 10<=v<29:return (*rgb,255)
            return (0,0,0,0)
        if furniture_frames is not None:
            from probes.genesis.period_cutaway import CONTEXT_FURNITURE
            if name in CONTEXT_FURNITURE.values():
                furniture_frames[name]=tuple(tuple(pix(cell_width+x,y) for x in range(cell_width))
                                             for y in range(32))
        yield "Graphics/Characters/$Imago"+name+".png",png(3*cell_width,128,pix)

def load_helper(project):
    path=project/"tools/planet_aeon_vxace.py"
    spec=importlib.util.spec_from_file_location("imago_vxace_local_helper",path)
    v=importlib.util.module_from_spec(spec);sys.modules[spec.name]=v;spec.loader.exec_module(v)
    return v
def map_tiles(world,room,*,acceptance=False):
    if not acceptance:
        from probes.genesis.period_art import cutaway
        return cutaway(world,room)
    floor=floor_cells(world,room)
    values=[0]*(WIDTH*HEIGHT*4)
    for y in range(HEIGHT):
        for x in range(WIDTH):
            values[x+y*WIDTH]=1536 if (x,y) in floor else 1537
    return HEIGHT,values

def native_tileset_names(acceptance):
    names=[b""]*9
    names[4]=b"ImagoFloor" if acceptance else b"ImagoCollision"
    return names

def build(project,output,*,acceptance=False,tv_lab=False,period_acceptance=False):
    if period_acceptance and (acceptance or tv_lab):raise ValueError("separate fixture modes required")
    if acceptance and tv_lab:raise ValueError("lab pairing and automated desktop acceptance are separate")
    project=project.resolve(strict=True);output=output.resolve()
    if project==output or project in output.parents:raise ValueError("output must be outside donor")
    v=load_helper(project);source=project/"Data"
    data,count,entries=v.read_script_entries(source/"Scripts.rvdata2")
    names=[e.name for e in entries]
    first=names.index("Vocab");last=names.index("Scene_Gameover")
    required={"Scene_Map","Scene_MenuBase","Window_Command","Window_Base","Game_Player","DataManager","SceneManager"}
    if not required.issubset(names[first:last+1]):raise ValueError("incomplete stock script input")
    # Only stock sections through Scene_Gameover; do not include Planet AEon
    # custom Materials or Main. Re-encode script arrays without symbol links.
    scripts=[(e.script_id,e.name,zlib.decompress(e.compressed_source)) for e in entries[first:last+1] if e.compressed_source]
    rooms=ROOMS if acceptance else PERIOD_ROOMS;events_by_room=EVENTS if acceptance else PERIOD_EVENTS
    height=HEIGHT if acceptance else PERIOD_HEIGHT
    mapping={}
    for room,events in events_by_room.items():
        for i,(id,*_) in enumerate(events,1):mapping[(rooms[room][0],i)]=id
    ruby_map="{"+",".join("[%d,%d]=>'%s'"%(k[0],k[1],id) for k,id in sorted(mapping.items()))+"}"
    script=b"IMAGO_TV_LABELLED_FACE_BUTTONS=true\n" if tv_lab else b""
    script+=b"\n".join((HERE/n).read_bytes() for n in ("native_audio.rb","context_client.rb","polar_controls.rb","stock_context.rb","stock_map.rb"))
    script+=("\nIMAGO_EVENTS="+ruby_map+"\n").encode()
    if acceptance or period_acceptance:
        script+=b"\n"+(HERE/"stock_acceptance.rb").read_bytes()+b"\n"
    script+=("\nLIVE_MODE="+("false" if acceptance else "true")+"\n").encode()
    if tv_lab:
        for name in ("controller_lifecycle.rb","tv_lab_input.rb","aim_controls.rb","tv_pairing.rb"):
            script+=b"\n"+(HERE/name).read_bytes()+b"\n"
    script+=b'''
DataManager.init
DataManager.setup_new_game
root=File.directory?("/Save") ? "/Save/ImagoContext" : "ImagoContext"
ImagoApartment.install(ImagoContextClient.new(root,true,true,true,true,true,true,true,LIVE_MODE,LIVE_MODE,LIVE_MODE,LIVE_MODE,LIVE_MODE))
SceneManager.goto(Scene_Map)
SceneManager.scene.main while SceneManager.scene
'''
    if not acceptance:
        script=(HERE/"period_cutaway.rb").read_bytes()+b"\n"+script
    scripts.append((99099999,"Imago Apartment",script))
    from probes.mailbox.probe import marshal_int,marshal_string
    def pack_scripts():
        out=b"\x04\x08["+marshal_int(len(scripts))
        for sid,name,body in scripts:
            out+=b"["+marshal_int(3)+b"i"+marshal_int(sid)+marshal_string(name.encode("utf-8"))+marshal_string(zlib.compress(body,9))
        return out
    template=v.read_rvdata2(source/"Map001.rvdata2")
    sysdata=v.read_rvdata2(source/"System.rvdata2")
    sysdata.update({"@start_map_id":1,"@start_x":OX+1,"@start_y":OY+2,"@edit_map_id":1,
                   "@party_members":[1],"@game_title":b"Imago Apartment","@opt_followers":False,
                   "@opt_use_midi":False,"@opt_transparent":False})
    for sound in sysdata["@sounds"]:sound["@name"]=b""
    # Stock Sound handles cursor/confirm/cancel/buzzer for native windows.
    for i,name in enumerate(("cursor","confirm","cancel","error")):
        sysdata["@sounds"][i].update({"@name":("Imago_"+name).encode(),"@volume":55,"@pitch":100})
    for name in ("@boat","@ship","@airship"):
        sysdata[name]["@character_name"]=b"";sysdata[name]["@start_map_id"]=0
    actors=v.read_rvdata2(source/"Actors.rvdata2")
    actors[1].update({"@name":b"Resident","@character_name":b"$ImagoResident","@character_index":0,"@face_name":b""})
    tilesets=v.read_rvdata2(source/"Tilesets.rvdata2")
    t=copy.deepcopy(tilesets[3]);t.update({"@id":1,"@name":b"Imago","@tileset_names":native_tileset_names(acceptance)})
    flags=[15]*8192;flags[0]=16;flags[1536]=0;flags[1537]=15
    for n in (2,3,4,5,6):flags[1536+n]=0
    for n in (7,8,9,10,11,12):flags[1536+n]=15
    if not acceptance:
        from probes.genesis.period_art import WALKABLE, BLOCKING, OVERLAYS
        for n in WALKABLE:flags[1536+n]=0
        for n in BLOCKING:flags[1536+n]=15
        for n in OVERLAYS:flags[1536+n]=16 # star: transparent art never supplies passage
    t["@flags"]={"__class__":"Table","__dump__":struct.pack("<5I",1,8192,1,1,8192)+struct.pack("<8192H",*flags)}
    def event(i,id,x,y,sprite,through):
        def page(name,sw=None,hidden=False):
            p=v.rpg_event_page([],character_name=b"" if hidden or not name else ("$Imago"+name).encode(),
                 priority_type=0 if hidden else 1,trigger=0,self_switch_ch=sw)
            p["@through"]=through or hidden
            return p
        if id=="terminal" and not acceptance:sprite="Typewriter"
        if sprite=="Door" and not acceptance:sprite="SideDoor"
        pages=[page(sprite)]
        if id in ("door.bedroom","door.entrance"):pages.append(page("DoorOpen" if acceptance else "SideDoorOpen",b"A"))
        elif id in ("book","crate","neighbor.body","wristwatch","water.bottle","food.packet","water.dispenser","water.glass","neighbor.jug","apartment.door.1","apartment.door.2","apartment.door.3","apartment.door.4","stairs.exit","lift.broken","stairs.up"):pages.append(page(sprite,b"A",True))
        return {"__class__":"RPG::Event","@id":i,"@name":id.encode(),"@x":x+OX,"@y":y+OY,"@pages":pages}
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);world=World(root/"world")
        try:
            world.commit("seed","operator",0,playable_apartment_operations(),role="operator")
            if not acceptance:
                world.commit("period","operator",world.revision,[{"op":"period.setup","actor":"sleeper.actor","context":{"controller":"sleeper.npc","principal":None,"generation":1}}],role="operator")
            if not acceptance:
                from imago_engine.traversal import Traversal
                from probes.genesis.map_contract import walk_portals
                from probes.genesis.period_cutaway import backdrops,fixed_offsets,lying_offset,camera_x,fixture_offsets
                offsets=fixed_offsets(world,events_by_room,rooms)
                encoded="{"+",".join("[%d,%d]=>[%d,%d]"%(*k,*v) for k,v in sorted(offsets.items()))+"}"
                sid,name,body=scripts[-1]
                links={}
                for _,a,(x,y),_,d,b,(nx,ny) in walk_portals(Traversal(world)):
                    links[(rooms[a][0],x+OX,y+OY,d)]=(rooms[b][0],nx+OX,ny+OY)
                encoded_links="{"+",".join("%s=>%s"%(list(k),list(v)) for k,v in sorted(links.items()))+"}"
                settings="IMAGO_FIXED_OFFSETS="+encoded+"\n"
                settings+="IMAGO_WALK_PORTALS="+encoded_links+"\n"
                settings+="IMAGO_LYING_OFFSET="+str(list(lying_offset(world,events_by_room)))+"\n"
                chair,seat,glass=fixture_offsets(world)
                settings+="IMAGO_CHAIR_OFFSET="+str(list(chair))+"\n"
                settings+="IMAGO_SEAT_OFFSET="+str(list(seat))+"\n"
                settings+="IMAGO_COUNTER_GLASS="+str(list(glass))+"\n"
                from imago_engine.geometry import Geometry
                camera={mid:camera_x(Geometry(world),room) for room,(mid,_,_) in rooms.items()}
                settings+="IMAGO_CAMERA_X={"+",".join("%d=>%d"%pair for pair in sorted(camera.items()))+"}\n"
                scripts[-1]=(sid,name,settings.encode()+body)
            packed=pack_scripts()
            output_data={"System":sysdata,"Actors":actors,"Tilesets":[None,t]}
            painted={}
            furniture_frames={} if not acceptance else None
            generated=tuple(assets(period=not acceptance,furniture_frames=furniture_frames))
            infos=[]
            for room,(mid,w,h) in rooms.items():
                height,values=map_tiles(world,room,acceptance=acceptance)
                parallax=b"" if acceptance else ("ImagoCutaway"+str(mid)).encode()
                if not acceptance:
                    a=backdrops(world,room,height,furniture_frames)
                    painted["Graphics/Parallaxes/"+parallax.decode()+".png"]=png(a.width,a.height,a.color)
                m=copy.deepcopy(template)
                m.update({"@width":WIDTH,"@height":height,"@tileset_id":1,"@display_name":room.title().encode(),
                    "@autoplay_bgm":False,"@autoplay_bgs":False,"@parallax_name":parallax,"@parallax_show":False,
                    "@parallax_loop_x":False,"@parallax_loop_y":False,
                    "@encounter_list":[],"@scroll_type":0,"@disable_dashing":True,
                    "@data":{"__class__":"Table","__dump__":v.pack_table_values(WIDTH,height,4,values)},
                    "@events":v.HashPairs([(i,event(i,*entry)) for i,entry in enumerate(events_by_room[room],1)])})
                output_data["Map%03d"%mid]=m
                infos.append((mid,{"__class__":"RPG::MapInfo","@name":room.title().encode(),"@order":mid,
                                  "@parent_id":0,"@expanded":False,"@scroll_x":272,"@scroll_y":208}))
            output_data["MapInfos"]=v.HashPairs(infos)
            with zipfile.ZipFile(output,"x",zipfile.ZIP_DEFLATED) as z:
                def write(name,body):
                    info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.external_attr=0o100644<<16
                    info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,body)
                write("Game.ini",b"[Game]\nLibrary=System\\RGSS301.dll\nScripts=Data\\Scripts.rvdata2\nTitle=Imago Apartment\nRTP=\n")
                write("Data/Scripts.rvdata2",packed)
                for name,obj in output_data.items():
                    path=root/(name+".rvdata2");v.write_rvdata2(path,obj);v.read_rvdata2(path)
                    write("Data/"+path.name,path.read_bytes())
                for name in ("Animations","Armors","Classes","CommonEvents","Enemies","Items","Skills","States","Troops","Weapons"):
                    write("Data/"+name+".rvdata2",(source/(name+".rvdata2")).read_bytes())
                for name,body in generated:write(name,body)
                for name,body in painted.items():write(name,body)
                from probes.genesis.audio_assets import assets as audio_assets
                for name,body in audio_assets():write(name,body)
            # Round-trip script structure and package integrity, without running
            # or redistributing donor sources.
            check=root/"Scripts.rvdata2";check.write_bytes(packed)
            _,_,out=v.read_script_entries(check)
            if out[-1].name!="Imago Apartment" or any("Planet AEon" in e.name for e in out):raise ValueError("unexpected script set")
            with zipfile.ZipFile(output) as z:
                if z.testzip() is not None:raise ValueError("invalid archive")
                if not acceptance:
                    selected=v.read_rvdata2(root/"Tilesets.rvdata2")[1]["@tileset_names"][4]
                    if selected!=b"ImagoCollision" or "Graphics/Tilesets/ImagoCollision.png" not in z.namelist():
                        raise ValueError("live cutaway must not display its passage tiles")
            return {"sha256":hashlib.sha256(output.read_bytes()).hexdigest(),"stock_scripts":len(out)-1,
                "maps":list(ROOMS),"events":len(mapping),"donor_scripts_sha256":hashlib.sha256((source/"Scripts.rvdata2").read_bytes()).hexdigest()}
        finally:world.close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--project",required=True,type=Path);p.add_argument("--output",required=True,type=Path)
    p.add_argument("--tv-lab",action="store_true")
    a=p.parse_args();print(json.dumps(build(a.project,a.output,tv_lab=a.tv_lab),indent=2))
