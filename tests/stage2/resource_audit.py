"""Production ARM layout, reproducible object probes and selected stack paths."""
from pathlib import Path
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile

from check_image import function
import firmware_provenance as fp
from firmware_provenance import require,output,sha


def measure_layout(build, gcc, flags, out):
    fields={
        'profile_session':'data workload token generation phase',
        'profile_data':'memory task vm count clock outcome loss caps service loss_overflow',
        'task_record':'cycles since residence ready_max wake_max response_max ready_n wake_n censored '
                      'late_ticks yields preempt slice response_n seeded_ready wake deadline_known '
                      'calls completed exceptions errors tcb key state reason',
        'vm_record':'entered request_at idle idle_since requested idling open dispatches unmatched '
                    'changes pairs errors owner previous',
        'pool_record':'requested open close pool arena header peak live created freed resizes failures '
                      'errors overflow changed close_valid',
        'timebase':'elapsed last hz max_gap state reading'}
    rows={}
    for name, members in fields.items():
        t='struct '+name if name!='timebase' else name
        rows[name+'.size']=f'sizeof({t})'
        rows[name+'.align']=f'_Alignof({t})'
        for member in members.split():
            rows[name+'.'+member+'.size']=f'sizeof((({t} *)0)->{member})'
            rows[name+'.'+member+'.offset']=f'offsetof({t},{member})'
    src=out/'layout.c'
    src.write_text('#include "profile_internal.h"\nconst uint32_t layout[]={\n'+',\n'.join(rows.values())+'\n};\n')
    obj=out/'layout.o'
    cmd=[gcc,*flags,'-I../Core/mrubyc','-c',str(src),'-o',str(obj)]
    print("layout",cmd,flush=True)
    subprocess.run(cmd,cwd=build,check=True)
    raw=out/'layout.bin'
    output(gcc.with_name("arm-none-eabi-objcopy"),'-O','binary','-j','.rodata.layout',obj,raw)
    values=dict(zip(rows,struct.unpack('<'+'I'*len(rows),raw.read_bytes())))
    for name, members in fields.items():
        values[name+'.internal_padding']=values[name+'.size']-sum(
            values[f'{name}.{member}.size'] for member in members.split())
        print(name,values[name+'.size'],'alignment',values[name+'.align'],
              'direct padding',values[name+'.internal_padding'])
    fp.dump(out/'layout.json',values)
    return values


def reconstruct(bundle, out):
    m=json.loads((bundle/'manifest.json').read_bytes())
    ss,o=m['snapshot'],m['observations']
    gcc=Path(o['tools']['gcc']['real'])
    require(fp.verify(bundle,Path("firmware"),True)==m["build_id"],"source or tool differs")
    root=out/bundle.name
    root.mkdir()
    count=0
    layout=None
    with tempfile.TemporaryDirectory() as tmp:
        copy=Path(tmp)/'firmware'
        shutil.copytree('firmware',copy,ignore=shutil.ignore_patterns('Debug','Release'))
        require(fp.tree(copy)==ss['original'],'original inventory')
        for f in ('.cproject', 'Core/mrubyc_src/profiler_config.h'):
            shutil.copyfile(bundle/Path(f).name, copy/f)
        require(fp.tree(copy)==ss['inputs'],'effective inventory')
        build=copy/ss['mode']
        build.mkdir()
        for row in m['compile']:
            src,=[a for a in row if a.endswith(('.c','.s'))]
            name=Path(src).stem
            if name not in {'rrt0','alloc','vm','start_mrubyc','stm32f4xx_it','main'} and not name.startswith('profile_'):
                continue
            obj=Path(row[row.index('-o')+1])
            (build/obj).parent.mkdir(parents=True,exist_ok=True)
            cmd=[str(gcc),*row[1:]]
            print('pre-import XML',cmd,flush=True)
            subprocess.run(cmd,cwd=build,check=True)
            h=sha(build/obj)
            if ss["mode"]=="Debug":
                original=Path(o["command"][o["command"].index("-import")+1])/"Debug"
                before=(build/obj).read_bytes()
                require(str(build).encode() in before and str(original).encode() in
                        (bundle/"firmware.elf").read_bytes(),"missing debug path evidence")
                print("DEBUG raw",name,h,"equal",h==o['objects']['./'+str(obj)])
                if name=="alloc":
                    (root/"alloc-raw.o").write_bytes(before)
                    readelf=gcc.with_name("arm-none-eabi-readelf")
                    print("readelf",readelf,sha(readelf))
                    for elf in (bundle/"firmware.elf",build/obj):
                        lines=output(readelf,"--debug-dump=info",elf).splitlines()
                        i=next(i for i,x in enumerate(lines) if x.endswith("../Core/mrubyc_src/alloc.c"))
                        print(elf,lines[i:i+2])
                prefix=f"-fdebug-prefix-map={build}={original}"
                print("DEBUG repeat, prefix only",prefix)
                subprocess.run([*cmd,prefix],cwd=build,check=True)
                h=sha(build/obj)
                if name=="alloc":
                    shutil.copyfile(build/obj,root/"alloc-remapped.o")
            require(h==o['objects']['./'+str(obj)],"independent object mismatch "+name)
            print('MATCH',name,h)
            if name.startswith('profile_') and m['configuration']['profile']['name']=='OFF':
                sections=output(gcc.with_name("arm-none-eabi-size"),"-A",build/obj)
                (root/(name+'.sections')).write_text(sections+'\n')
                require(not re.search(r'^\.(?:text|[br]?data|rodata|bss|init_array)\S*\s+[1-9]\d*\s',sections,re.M),
                        "nonempty OFF module "+name)
            if name=='profile_session' and bundle.name=='summary':
                flags=[x for x in row[2:row.index('-o')] if x!='-c' and
                       not x.startswith(('-M','-fstack-usage','-fcyclomatic'))]
                layout=measure_layout(build,gcc,flags,out)
            count+=1
    require(count==14,"object coverage")
    print("independent rebuild without IDE metadata rewrite",bundle.name,count)
    return layout


def static_frames(ins):
    result={}
    for p in sorted(ins.rglob('*.su')):
        for line in p.read_text().splitlines():
            full,size,kind=line.split('\t')
            name=full.split(':')[-1]
            result[name]=int(size)
    return result


def estimate(root,out,images,layout):
    labels=['off','summary','pair-off','pair-summary','qualification','minimal','Release-C-off',
            'Release-C-summary','Debug-C-off','Debug-C-summary']
    names=['main','start_mrubyc','mrbc_run','mrbc_tick','SysTick_Handler','mrbc_raw_alloc',
           'mrbc_raw_realloc','mrbc_raw_free','profile_begin','profile_finish','profile_walk',
           'profile_application_prepare','profile_now','profile_heartbeat','profile_transition',
           'profile_enter','profile_leave','profile_commit','profile_emit','experiment_setup',
           'experiment_run','experiment_report']
    frames={}
    static={}
    for name in labels:
        ins=root/name/'inspection'
        n=images[name]
        nm=(ins/'symbols.txt').read_text()
        s=static_frames(ins)
        owned=sum(n['allocations'].values())
        sec=n['sections']
        ram=n['sizes']['static_ram']
        require(ram==sum(sec[k][0] for k in ['.data','.bss','._user_heap_stack']),"RAM")
        require(re.search(r" 00007800 b memory_pool$",nm,re.M),"pool capacity")
        require(re.search(r"^20018000 [A-Z] _estack$",nm,re.M),"MSP end")
        heap,stack=[int(re.search(r"^(\w+) A _Min_"+k+"_Size$",nm,re.M)[1],16) for k in ['Heap','Stack']]
        require(heap==512 and stack==(8192 if name=='qualification' else 1024),"link reserves")
        before=images['off' if '-C-' not in name else name.split('-C-')[0]+'-C-off']
        delta=ram-before['sizes']['static_ram']
        pad=delta-owned-(stack-1024)
        static[name]=dict(owned_symbols=owned,net_padding=pad,ram_delta=delta,heap=heap,stack=stack,
                          section_delta={k:sec[k][0]-before['sections'][k][0]
                                         for k in ['.text','.rodata','.data','.bss','._user_heap_stack']})
        frames[name]={k:s[k] for k in names if k in s}
        print(name,static[name])
    require(layout['profile_session.size']==images['summary']['allocations']['profile'],"ARM context size")
    require(layout['profile_data.task.size']==8*layout['task_record.size'],"slot array")
    require(static['summary']['net_padding']==9 and static['summary']['owned_symbols']==1599,"RAM reconciliation")
    ins=root/'summary/inspection'
    s=static_frames(ins)
    asm=(ins/'linked.asm').read_text()
    wrapper=function(asm,'__aeabi_uldivmod')
    divider=function(asm,'__udivmoddi4')
    require('[sp, #-16]!' in wrapper and 'sp!, {r4, r5, r6, r7, r8, r9, sl, lr}' in divider,
            "libgcc prologues changed")
    s.update(__aeabi_uldivmod=16,__udivmoddi4=32)
    # GCC .su records the base constprop name. Check the sole linked clone.
    require(re.findall(r"<(UART_WaitOnFlagUntilTimeout[^>]+)>:",asm) ==
            ["UART_WaitOnFlagUntilTimeout.constprop.0"], "ambiguous HAL stack estimate")
    s["UART_WaitOnFlagUntilTimeout.constprop.0"]=s["UART_WaitOnFlagUntilTimeout.constprop"]
    paths={}
    for label,path in {
        'start':['profile_begin','profile_memory_begin','profile_walk'],
        'enter':['profile_enter','profile_now','tb_read','update','tb_observe'],
        'leave':['profile_leave','profile_now','tb_read','update','tb_observe'],
        'tick':['SysTick_Handler','profile_heartbeat','profile_now','tb_read','update','tb_observe'],
        'wake':['SysTick_Handler','mrbc_tick','profile_transition','profile_now','tb_read','update','tb_observe'],
        'decimal':['main','start_mrubyc','profile_emit','population','run','row','number','__aeabi_uldivmod','__udivmoddi4'],
        'UART':['main','start_mrubyc','profile_emit','population','run','row','send_line','profile_port_send',
                'HAL_UART_Transmit','UART_WaitOnFlagUntilTimeout.constprop.0']
    }.items():
        # Count only simultaneously live caller frames. A b.w tail call discards its frame.
        live=0
        for a,b in zip(path,path[1:]):
            body=function(asm,a)
            if a=='send_line':
                require(re.search(r'\bblx\s+r3',body),"expected function pointer")
            elif not re.search(r'\bbl\s+\w+ <'+re.escape(b)+'>',body):
                require(re.search(r'\bb\.w\s+\w+ <'+re.escape(b)+'>',body),"missing call "+a+" -> "+b)
                continue
            live+=s[a]
        live+=s[path[-1]]
        paths[label]=dict(frames={k:s[k] for k in path},selected_bytes=live)
        print(label,paths[label])
    fp.dump(out/'resources.json',dict(static=static,frames=frames,chains=paths))


if __name__=='__main__':
    root,results,out=map(Path,sys.argv[1:])
    out=out.resolve()
    if out.exists():
        sizes=json.loads((out/'layout.json').read_bytes())
        require((out/'Debug-C-off/alloc-remapped.o').is_file(), "unfinished rebuild")
    else:
        out.mkdir()
        for label in ('off','Debug-C-off','summary'):
            sizes=reconstruct(root/label,out)
    estimate(root,out,json.loads(results.read_bytes())["images"],sizes)
