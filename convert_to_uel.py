import argparse
import re
import math
import os

def check_element_type(line):
    line_upper = line.upper()
    if line_upper.startswith("*ELEMENT"):
        match = re.search(r"TYPE=([A-Z0-9]+)", line_upper)
        if match:
            return match.group(1)
    return None

def get_elset(line):
    line_upper = line.upper()
    match = re.search(r"ELSET=([a-zA-Z0-9_-]+)", line_upper)
    if match:
        return match.group(1)
    return None

def get_material(line):
    line_upper = line.upper()
    match = re.search(r"MATERIAL=([a-zA-Z0-9_-]+)", line_upper)
    if match:
        # Returning original case for presentation if possible, but matching upper is fine
        # We can just match original case:
        match_orig = re.search(r"(?i)MATERIAL=([a-zA-Z0-9_-]+)", line)
        if match_orig:
            return match_orig.group(1)
    return "Material-1" # Fallback

def replace_elset(line, new_elset):
    return re.sub(r"(?i)(ELSET=)[a-zA-Z0-9_-]+", r"\g<1>" + new_elset, line)

def create_uel_inp(input_file, output_file, props, uel_type="U1", nodes=4, var=48):
    with open(input_file, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()
        
    print(f"Reading {input_file} (Total lines: {len(lines)})")

    max_el_id = 0
    el_blocks = []
    
    in_element_block = False
    current_block = []
    current_elset = "SOLID"
    current_type = "CPE4"
    block_start_idx = -1
    
    i = 0
    while i < len(lines):
        line = lines[i]
        line_clean = line.strip()
        
        if line_clean.upper().startswith("*ELEMENT"):
            elem_type = check_element_type(line_clean)
            if elem_type and not elem_type.startswith("U"):  
                in_element_block = True
                block_start_idx = i
                current_type = elem_type
                eset = get_elset(line_clean)
                current_elset = eset if eset else "SOLID"
                i += 1
                continue
                
        if in_element_block:
            if line_clean.startswith("*") or len(line_clean) == 0:
                el_blocks.append({
                    "start": block_start_idx,
                    "end": i,
                    "type": current_type,
                    "elset": current_elset,
                    "lines": current_block
                })
                in_element_block = False
                current_block = []
                continue
            
            parts = line_clean.split(",")
            if len(parts) > 1:
                try:
                    eid = int(parts[0].strip())
                    max_el_id = max(max_el_id, eid)
                    current_block.append(line_clean)
                except ValueError:
                    pass
        i += 1
        
    if in_element_block:
        el_blocks.append({
            "start": block_start_idx,
            "end": i,
            "type": current_type,
            "elset": current_elset,
            "lines": current_block
        })

    if not el_blocks:
        print("Error: No *Element blocks found!")
        return False
        
    order = int(math.log10(max_el_id)) if max_el_id > 0 else 1
    offset = 10 * (10 ** order)
    print(f"Calculated Dummy Element Offset: {offset}")

    out_lines = []
    i = 0
    main_instance_name = None
    visual_elsets = set()
    first_dummy_id = None
    target_material_name = "Material-1" # Default fallback
    found_material_block = False
    
    # Pre-scan to find target material name from Solid Section
    for line in lines:
        if line.upper().strip().startswith("*SOLID SECTION"):
            target_material_name = get_material(line)
            
    injected_solid_sec = False

    
    while i < len(lines):
        line = lines[i]
        line_clean = line.strip()
        line_upper = line_clean.upper()
        
        # 1. 替换 Element 为 UEL
        is_block_start = False
        for b in el_blocks:
            if i == b["start"]:
                is_block_start = True
                block = b
                break
                
        if is_block_start:
            elset = block["elset"]
            visual_elsets.add(elset)
            
            prop_str = ", ".join([str(p) for p in props])
            num_props = len(props)
            
            if not getattr(create_uel_inp, 'injected_u1_decl', False):
                out_lines.append("*************************************************\n")
                out_lines.append(f"*User element, nodes={nodes}, type={uel_type}, properties={num_props}, coordinates=2, var={var}\n")
                out_lines.append("1,2\n")
                out_lines.append("1,3\n")
                out_lines.append("*************************************************\n")
                create_uel_inp.injected_u1_decl = True

            out_lines.append(f"*ELEMENT, TYPE={uel_type}, ELSET={elset}\n")
            
            for el_line in block["lines"]:
                out_lines.append(el_line + "\n")
                
            out_lines.append(f"*UEL PROPERTY, ELSET={elset}\n")
            out_lines.append(prop_str + "\n")
            
            vis_type = block['type']
                
            out_lines.append(f"*Element, type={vis_type}, elset=Visualization\n")
            for el_line in block["lines"]:
                parts = el_line.split(",")
                eid = int(parts[0].strip())
                new_eid = eid + offset
                if first_dummy_id is None:
                    first_dummy_id = new_eid
                new_line = f" {new_eid}, " + ", ".join(parts[1:]).strip()
                out_lines.append(new_line + "\n")
                
            i = block["end"]
            continue

        # 2. 修改 原来的 Solid Section 使其作用于 Visualization
        if line_upper.startswith("*SOLID SECTION"):
            target_eset = get_elset(line_clean)
            tm = get_material(line)
            if tm: target_material_name = tm
            
            if not injected_solid_sec:
                new_line = replace_elset(line, "Visualization")
                out_lines.append(new_line)
                injected_solid_sec = True
            i += 1
            continue
                
        # 3. 如果原文件有 *MATERIAL，彻底删除不要并将其重写
        if line_upper.startswith("*MATERIAL"):
            found_material_block = True
            mat_name = get_material(line)
            if mat_name: target_material_name = mat_name
            i += 1
            while i < len(lines):
                c = lines[i].strip()
                if c.startswith("**") or c == "":
                    i += 1
                    continue
                if c.startswith("*") and not c.upper().startswith("*ELASTIC") and not c.upper().startswith("*DENSITY"):
                    break
                i += 1
            continue

        # 3.5 删除原有的 *AMPLITUDE，因为我们在下面会专门注入循环疲劳Amplitude
        if line_upper.startswith("*AMPLITUDE"):
            i += 1
            while i < len(lines):
                c = lines[i].strip()
                if c.startswith("**") or c == "":
                    i += 1
                    continue
                if c.startswith("*"):
                    break
                i += 1
            continue

        # 4. 在 Step 之前注入必要的基础设施
        if line_upper.startswith("*STEP"):
            out_lines.append("** ----- Injected Materials and Fatigue Amplitude -----\n")
            out_lines.append(f"*Material, name={target_material_name}\n")
            out_lines.append("*Depvar\n")
            out_lines.append(f"      12,\n")
            out_lines.append("1, S11, S11\n")
            out_lines.append("2, S22, S22\n")
            out_lines.append("3, S33, S33\n")
            out_lines.append("4, S12, S12\n")
            out_lines.append("5, E11, E11\n")
            out_lines.append("6, E22, E22\n")
            out_lines.append("7, E33, E33\n")
            out_lines.append("8, E12, E12\n")
            out_lines.append("9, PHI, PHI\n")
            out_lines.append("10, ALP, ALP\n")
            out_lines.append("11, ALB, ALB\n")
            out_lines.append("12, Ac, Ac\n")
            out_lines.append("*User Material, constants=0\n")
            out_lines.append("**\n")
            
            # 注入疲劳载荷 Amplitude
            out_lines.append("*Amplitude, name=Amp-1\n")
            out_lines.append("*include, input=Amplitude.txt\n")
            
            out_lines.append("** ------------------------------------\n")
            
            # 强制替换 unsymm=NO 为 unsymm=YES
            if "UNSYMM=NO" in line_upper:
                line = re.sub(r"(?i)unsymm=no", "unsymm=YES", line)
            elif "UNSYMM" not in line_upper:
                line = line.rstrip() + ", unsymm=YES\n"
                
            out_lines.append(line)
            i += 1
            continue
            
        # [NEW] 替换已有的 Solution Technique (不在这里注入 Controls，留到 *End Step 前统一注入)
        if line_upper.startswith("*SOLUTION TECHNIQUE"):
            out_lines.append("*Solution Technique, type=QUASI-NEWTON\n")
            i += 1
            continue
            
        procedure_keywords = (
            "*STATIC", "*COUPLED", "*DYNAMIC", "*VISCO", 
            "*HEAT TRANSFER", "*SOILS", "*GEOSTATIC", 
            "*BUCKLE", "*FREQUENCY", "*STEADY STATE"
        )
        if line_upper.startswith(procedure_keywords):
            out_lines.append("*Static, direct\n")
            i += 1
            continue
            
        # 5. 清理原有的所有不兼容输出请求以及原有的 *CONTROLS (我们已重新注入新的 Controls)
        if line_upper.startswith("*OUTPUT") or line_upper.startswith("*NODE OUTPUT") or line_upper.startswith("*ELEMENT OUTPUT") or line_upper.startswith("*CONTACT OUTPUT") or line_upper.startswith("*CONTROLS") or line_upper.startswith("*RESTART"):
            i += 1
            while i < len(lines):
                c = lines[i].strip()
                if c.startswith("**") or c == "":
                    i += 1
                    continue
                if c.startswith("*"):
                    break
                i += 1
            continue
            
        # [NEW] Extract Instance Name dynamically to safely reference part-level sets in global Step
        if line_upper.startswith("*INSTANCE"):
            m = re.search(r"(?i)name\s*=\s*([^,]+)", line)
            if m:
                main_instance_name = m.group(1).strip()
                
        # 6. 在 End Step 前统一注入 Controls + 输出请求
        #    顺序严格遵循: Boundary → Solution Technique → Controls → Restart → Output → End Step
        if line_upper.startswith("*END STEP"):
            out_lines.append("** --- Injected Controls & Outputs ---\n")
            out_lines.append("*Solution Technique, type=QUASI-NEWTON, reform kernel=25\n")
            out_lines.append("*Controls, reset\n")
            out_lines.append("*Controls, parameters=time incrementation\n")
            out_lines.append(" 10000,10000,8000,12000,500, 5, , , , \n")
            out_lines.append(" , , , , , , , ,\n")
            out_lines.append("*Restart, write, frequency=0\n")
            out_lines.append("** \n")
            out_lines.append("*Output, field, frequency=1\n")
            out_lines.append("*Node Output\n")
            out_lines.append("U, RF, NT\n")
            if main_instance_name:
                out_lines.append(f"*Element Output, elset={main_instance_name}.Visualization\n")
            else:
                out_lines.append("*Element Output, directions=YES\n")
            out_lines.append("SDV\n")
            out_lines.append("** ---------------------------------\n")
            out_lines.append(line)
            i += 1
            continue
            
        out_lines.append(line)
        i += 1

    with open(output_file, 'w', encoding='utf-8') as f:
        f.writelines(out_lines)
    
    print(f"Successfully generated full UEL INP: {output_file}")
    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", help="Input .inp file path")
    parser.add_argument("output", help="Output .inp file path")
    parser.add_argument("--E", type=float, default=210000.0)
    parser.add_argument("--nu", type=float, default=0.3)
    parser.add_argument("--lc", type=float, default=0.004)
    parser.add_argument("--Gc", type=float, default=2.7)
    parser.add_argument("--k", type=float, default=1e-7)
    parser.add_argument("--fatigue", type=int, default=1)
    parser.add_argument("--nodes", type=int, default=4)
    parser.add_argument("--var", type=int, default=48)
    args = parser.parse_args()
    
    props = [args.E, args.nu, args.lc, args.Gc, args.k, args.fatigue]
    create_uel_inp(args.input, args.output, props, nodes=args.nodes, var=args.var)
