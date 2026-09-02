from pathlib import Path
import glob, os
import re
import sys
import numpy as np

coord = lambda x: np.floor(float(x)/50*100)/100

WIRES = {}

tikzset_defs = set()
TIKZSET = """\\tikzset{
    partial ellipse/.style args={#1:#2:#3}{
        insert path={+ (#1:#3) arc (#1:#2:#3)}
    }
}"""
TIKZCODE = ""

unitvec = lambda vec: vec / np.linalg.norm(vec)

angle = lambda v: np.degrees(np.arctan2(v[1], v[0]))

node_degree = {}

# Cache for symbol search roots to avoid repeated filesystem scans.
SYMBOL_SEARCH_DIRS = None

def normalize_symbol_name(sym_name):
    
    # Normalize separators and enforce the .asy extension for a stable key.
    
    sym_name = sym_name.strip()
    sym_name = re.sub(r"[\\\\/]+", "/", sym_name)
    
    if not sym_name.lower().endswith(".asy"):
        sym_name += ".asy"
    
    return sym_name

def get_symbol_search_dirs():
    
    # Build search roots from env overrides and common LTspice install paths.
    
    global SYMBOL_SEARCH_DIRS
    
    if SYMBOL_SEARCH_DIRS is not None:
        return SYMBOL_SEARCH_DIRS
    
    paths = []
    
    env_vars = ("LTSPICE_SYM_PATH", "LTSPICE_LIB_SYM", "LTSPICE_SYM_DIRS")
    
    for env_var in env_vars:
        env_value = os.environ.get(env_var)
        if not env_value:
            continue
        for path in env_value.split(os.pathsep):
            if not path:
                continue
            p = Path(path).expanduser()
            if p.is_dir():
                paths.append(p)
    
    home = Path.home()
    
    candidates = [
        home / "Documents" / "LTspiceXVII" / "lib" / "sym",
        home / "Documents" / "LTspice" / "lib" / "sym",
    ]

    # LTspice uses a different default location on macOS.  Linux builds and
    # Wine installations commonly keep the same Documents layout as Windows.
    if sys.platform == "darwin":
        candidates.append(
            home / "Library" / "Application Support" / "LTspice" / "lib" / "sym"
        )
    elif sys.platform.startswith("linux"):
        candidates.append(home / "Documents" / "LTspiceXVII" / "lib" / "sym")
    
    localapp = os.environ.get("LOCALAPPDATA")
    if localapp:
        candidates.append(Path(localapp) / "LTspice" / "lib" / "sym")
        candidates.append(Path(localapp) / "Programs" / "LTspice" / "lib" / "sym")
    
    programfiles = os.environ.get("PROGRAMFILES")
    if programfiles:
        candidates.append(Path(programfiles) / "LTspice" / "lib" / "sym")
        candidates.append(Path(programfiles) / "Analog Devices" / "LTspice" / "lib" / "sym")
    
    programfilesx86 = os.environ.get("PROGRAMFILES(X86)")
    if programfilesx86:
        candidates.append(Path(programfilesx86) / "LTspice" / "lib" / "sym")
        candidates.append(Path(programfilesx86) / "Analog Devices" / "LTspice" / "lib" / "sym")
    
    for candidate in candidates:
        if candidate.is_dir() and candidate not in paths:
            paths.append(candidate)
    
    SYMBOL_SEARCH_DIRS = paths
    
    return SYMBOL_SEARCH_DIRS

def resolve_symbol_path(sym_name, local_dir):
    
    # Resolve a symbol name to an existing .asy path (local first, then LTspice).
    
    sym_rel = normalize_symbol_name(sym_name)
    
    candidates = []
    
    if local_dir:
        candidates.append(Path(local_dir) / sym_rel)
    
    candidates.append(Path(sym_rel))
    
    for base in get_symbol_search_dirs():
        candidates.append(Path(base) / sym_rel)
    
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    
    return None

def cleanup_text(text):
    
    text = text.replace("_", "\\_")
    
    return text

def rotate_vec(vec, deg):
    
    theta = np.deg2rad(deg)
    rot = np.array([[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]])
    return np.dot(rot, vec)

def name_of_component(component):
    
    # Make a TikZ pic name from the symbol key/path (no slashes or drive letter).
    
    component = str(component)
    component = component.replace("\\", "/")
    component = component.replace(":", "")
    
    return component.replace("/", "-")

def tikz_add(s):
    
    global TIKZCODE
    
    TIKZCODE += s + "\n"
    
def add_symbol(symfile, symkey=None):
    
    global TIKZSET
    
    if symkey is None:
        symkey = symfile
    
    # Track symbols by key so the pic name does not depend on filesystem paths.
    tikzset_defs.add(symkey)
    
#     \tikzset{ pics/res.asy/.style args={#1/#2}{
# code={
# \draw (0.32,1.76) to (0.32,1.92);\draw (0.0,1.6) to (0.32,1.76);\draw (0.64,1.28) to (0.0,1.6);\draw (0.0,0.96) to (0.64,1.28);\draw (0.64,0.64) to (0.0,0.96);\draw (0.32,0.32) to (0.32,0.48);\draw (0.32,0.48) to (0.64,0.64);\draw (0.72,0.8) node {#1};\draw (0.72,1.52) node {#2};
# }
# }
# }

    with open(symfile, "r") as f:
        
        TIKZSET += "\\tikzset{ pics/" + name_of_component(symkey) + "/.style args={#1*^*#2}{code={"
        
        for i in f.read().split("\n"):
            
            cmd = i.split(" ")
            
            if cmd[0] == "LINE":
                
                coords = [coord(i) for i in cmd[2:6]]
                
                style = cmd[1]
                
                TIKZSET += f"\draw ({coords[0]},{coords[1]}) to ({coords[2]},{coords[3]});\n"
                
            elif cmd[0] == "CIRCLE":
                
                coords = [coord(i) for i in cmd[2:6]]
                
                style = cmd[1]
                
                pos = np.array(coords[0:2])
                size = abs(pos - coords[2:4])/2
                
                pos += size
                
                TIKZSET += f"\draw ({pos[0]},{pos[1]}) ellipse ({size[0]} and {size[1]});\n"
                
            elif cmd[0] == "ARC":
                
                coords = np.array([coord(i) for i in cmd[2:10]])
                
                pos = coords[0:2]
                
                size = abs(pos - coords[2:4])/2
                
                center = (pos + coords[2:4])/2
                
                theta_i = angle(coords[6:8]-center)
                theta_f = angle(coords[4:6]-center)
                
                TIKZSET += f"\draw ({center[0]},{center[1]}) [partial ellipse={theta_i}:{theta_f}:{size[0]} and {size[1]}];\n"
                
            elif cmd[0] == "WINDOW":
                
                # WINDOW 0 24 16 Left 2
                # WINDOW 1 36 80 Left 2
                
                type = cmd[1]
                pos = [coord(i) for i in cmd[2:4]]
                
                alignment = cmd[4]
                fontsize = cmd[5]
                
                text = ""
                
                if type=="0": 
                    text = "#1"
                elif type=="3": 
                    text = "#2"
                
                TIKZSET += f"\\draw ({pos[0]},{pos[1]}) node[yscale=-1] {{{text}}};\n"
                
        TIKZSET += "}}}\n"

def draw_symbol(symfile, loc, angle, data0, data3, symkey=None):
    
    global TIKZCODE
    
    if symkey is None:
        symkey = symfile
    
    if data0==None: data0 = ""
    if data3==None: data3 = ""
    
    data0, data3 = cleanup_text(data0), cleanup_text(data3)
    
    if symkey in tikzset_defs:
        # place in circ
        pass
    else:
        add_symbol(symfile, symkey)
            
    tikz_add(f"\path[rotate around ={'{'}{angle}:({loc[0]}, {loc[1]}){'}'}, anchor=west, transform shape] ({loc[0]}, {loc[1]}) pic{{{name_of_component(symkey)}={data0}*^*{data3}}};")

def incremenet_node_degree(p):
            
    try:
        node_degree[p] += 1
    except:
        node_degree[p] = 0
    
def text_window(text, pos, angle, align_vec=[0, 1]):
    
    if NO_COMMENTS_AND_COMMANDS == True: return
    
    global TIKZCODE
    
    align_cmd = ""
    
    align_vec = rotate_vec(align_vec, angle)
    
    if angle == 90 or angle == 270:
        align_vec = rotate_vec(align_vec, -90)
    
    if np.allclose(align_vec, [0, 1]):
        align_cmd = "[below]"
    elif np.allclose(align_vec, [0, -1]):
        align_cmd = "[above]"
    elif np.allclose(align_vec, [1, 0]):
        align_cmd = "[left]"
    elif np.allclose(align_vec, [-1, 0]):
        align_cmd = "[right]"
    
    TIKZCODE +=  f"\\draw ({pos[0]},{pos[1]}) node {align_cmd} {{{cleanup_text(text)}}};\n"
    
def parse_circuit(circuit, component_name, component_value, local_dir):
    
    global TIKZCODE
    
    circuit_split = circuit.split("\n")
    
    k=-1
    for i in circuit_split:
        
        k+=1
        
        cmd = i.split(" ")
        
        if "WIRE" in cmd[0]:
            
            # print(i)
            
            coords = [coord(i) for i in cmd[1:5]]
            
            tikz_add(f"\\draw ({coords[0]},{coords[1]}) to ({coords[2]},{coords[3]});")
            
            WIRES[(coords[0],coords[1])] = (coords[2],coords[3])
            WIRES[(coords[2],coords[3])] = (coords[0],coords[1])
            
            incremenet_node_degree((coords[0],coords[1]))
            incremenet_node_degree((coords[2],coords[3]))
            
        elif "FLAG" in cmd[0]:
            
            # tikz_add("%" + i)
            
            coords = [coord(i) for i in cmd[1:3]]
            
            node_type = cmd[3]
            
            if node_type == "0":
                draw_symbol("gnd.asy", coords, 0, "", "")
            
            # print(f"({coords[0]},{coords[1]}) to ({coords[0]},{coords[1]}) {node_type}")
            
        elif "TEXT" in cmd[0]:
            
            pos = [coord(i) for i in cmd[1:3]]
            
            if cmd[3] == "VBottom": cmd[3] = [0, -1]
            elif cmd[3] == "VTop": cmd[3] = [0, 1]
            elif cmd[3] == "Left": cmd[3] = [-1, 0]
            elif cmd[3] == "Right": cmd[3] = [1, 0]
            
            text = ' '.join(cmd[5:]) #[1:] # the [1:] removes the [; or !] char at the beginning of comment
            
            # TODO: cmd 4 is size (and add support for symbol window and symbol compiler!)
            
            text_window(text, pos, 0, align_vec=cmd[3])
            
        elif "SYMBOL" in cmd[0]:

            # if sys.platform == "darwin":
            #     os.chdir(os.path.expanduser('~') + "/Library/Application Support/LTspice/lib/sym")
            
            # elif sys.platform == "linux" or sys.platform == "linux2":
            #     os.chdir(os.path.expanduser('~') + "/Documents/LTspiceXVII/lib/sym")
                
            # elif sys.platform == "win32":
            #     os.chdir(os.path.expanduser('~') + "/Documents/LTspiceXVII/lib/sym")
            
            # Symbol names in .asc can include subfolders (e.g., OpAmps\\UniversalOpAmp).
            sym_name = cmd[1]
            
            coords = np.array( [coord(i) for i in cmd[2:4]] )
            
            angle = int(cmd[4][1:])
            
            # Use the normalized name as a stable key for the TikZ pic.
            symkey = normalize_symbol_name(sym_name)
            symfile = resolve_symbol_path(sym_name, local_dir)
            
            klocal = 0
            
            data0 = ""
            data3 = ""
            
            window0, window3 = None, None
            
            while klocal<100:
                klocal+=1
                
                cmd = circuit_split[k+klocal].split(" ")
                
                if cmd[0]=="SYMATTR":
                    if cmd[1] == "InstName" and component_name:
                        if data0!=None: 
                            data0 = ' '.join(cmd[2:])
                        else:
                            pos = np.array([coord(window0[i]) for i in [0, 1]])
                            pos = rotate_vec(pos, angle)+coords
                            
                            if window0[2] == "VBottom": window0[2] = [0, -1]
                            elif window0[2] == "VTop": window0[2] = [0, 1]
                            elif window0[2] == "Left": window0[2] = [-1, 0]
                            elif window0[2] == "Right": window0[2] = [1, 0]
                            
                            text_window( ' '.join(cmd[2:]), pos, angle, align_vec=window0[2])
                            
                    elif cmd[1] == "Value" and component_value: 
                        if data3!=None: 
                            data3 = ' '.join(cmd[2:])
                        else:
                            pos = [coord(window3[i]) for i in [0, 1]]
                            pos = rotate_vec(pos, angle)+coords
                            
                            if window3[2] == "VBottom": window3[2] = [0, -1]
                            elif window3[2] == "VTop": window3[2] = [0, 1]
                            elif window3[2] == "Left": window3[2] = [-1, 0]
                            elif window3[2] == "Right": window3[2] = [1, 0]
                            
                            text_window( ' '.join(cmd[2:]), pos, angle, align_vec=window3[2])
                            
                elif cmd[0]=="WINDOW":
                    if cmd[1] == "0":
                        window0 = cmd[2:]
                        data0 = None
                    elif cmd[1] == "3":
                        window3 = cmd[2:]
                        data3 = None
                    
                elif cmd[0] not in {"WINDOW"}:
                    break
            
            if symfile is None:
                # Warn and skip to avoid crashing on missing symbols.
                print(f"Warning: symbol file not found for {sym_name}", file=sys.stderr)
                continue
            
            draw_symbol(symfile, coords, angle, data0, data3, symkey=symkey)
            
            
            
            # if "Voltage" in cmd[1]:
                
            #     print(f"({coords[0]},{coords[1]}) to [V,v<=$V_1$,rotate={angle}] ({coords[0]},{coords[1]})")
            
    tikz_add(";")

def post_process_circuit():
    
    global TIKZCODE
    
    for node, degree in node_degree.items():
        
        if degree > 1:
            
            draw_symbol("node.asy", node, 0, "", "")

def circ_to_latex(circuit, component_name=False, component_value=False, local_dir=".", entire_page=False):
    
    res = ""
    
    add_symbol("gnd.asy")
    add_symbol("node.asy")
    
    parse_circuit(circuit, component_name, component_value, local_dir)
    
    post_process_circuit()

    if entire_page: res += "\documentclass[tikz,border=5mm]{standalone}\n"
    res += TIKZSET
    if entire_page: res += "\n\\begin{document}"
    res += "\\begin{tikzpicture}[yscale = -1]\n"
    res += TIKZCODE
    res += "\n\end{tikzpicture}"
    if entire_page: res += "\end{document}"
    
    return res

def detect_encoding(file_path, expected_str: str = '') -> str:
    """
    Simple strategy to detect file encoding.  If an expected_str is given the function will scan through the possible
    encodings and return a match.
    If an expected string is not given, it will use the second character is null, high chances are that this file has an
    'utf_16_le' encoding, otherwise it is assuming that it is 'utf-8'.
    :param file_path: path to the filename
    :type file_path: str
    :param expected_str: text which the file should start with
    :type expected_str: str
    :return: detected encoding
    :rtype: str
    """
    for encoding in ('utf-8', 'utf-16-le', 'cp1252', 'cp1250', 'shift-jis'):
        try:
            with open(file_path, 'r', encoding=encoding) as f:
                lines = f.readlines()
                f.seek(0)
        except UnicodeDecodeError:
            # This encoding didn't work, let's try again
            continue
        else:
            if expected_str:
                if not expected_str in lines[0]:
                    # File did not start with expected string
                    # Try again with a different encoding (This is unlikely to resolve the issue)
                    continue
            if encoding == 'utf-8' and lines[0][1] == '\x00':
                continue
            return encoding
    else:
        raise UnicodeError("Unable to detect log file encoding")

def open_file(file):
    
    with open(file, "rb") as f:
        return decode_data(f.read()), os.path.dirname(os.path.realpath(file))

def decode_data(data):
    
    return data.decode(detect_encoding(sys.argv[1], "Version"))
    
    # data = data.replace(b'\x00', b'')
    
    try:
        circuit = data.decode('utf-16-le')
        print(circuit)
    except:
        try:
            circuit = data[1:].decode('utf-8')
        except:
            circuit = data[2:].decode('utf-8')
            
    return circuit

# def try_to_read(file):

if __name__=="__main__":
    
    try:
        import pyperclip
        clipboard = True
    except:
        clipboard = False
        print("If you want the result copied to your clipboard, run [pip install pyperclip]")

    circuit, dir = open_file(sys.argv[1])
    
    NO_COMMENTS_AND_COMMANDS = True

    res = circ_to_latex(circuit, component_name=False, component_value=False, local_dir=dir, entire_page=True)
    
    if clipboard:
        pyperclip.copy(res)
        print("latex code copied to clipboard")
        
    else:
        print("\n\n\n", res)
