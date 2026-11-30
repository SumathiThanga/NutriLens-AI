"""Conservative parser for a single product's ingredient declaration.
Input must be ingredient text, not an entire web page. No safety conclusions.
"""
import re

INS = re.compile(r'\bINS\s*(\d{3,4})(?!\d)(?:\s*\(\s*([ivx]+)\s*\)|\s+([ivx]+)\b)?', re.I)
REFERENCE = {'330':'Citric acid','965(i)':'Maltitol','492':'Sorbitan tristearate','322(i)':'Lecithin','500(ii)':'Sodium hydrogen carbonate','521':'Aluminium sodium sulphate'}
# Limited local reference; unknown codes retain evidence without a guessed name.
REFERENCE.update({'503(ii)':'Ammonium hydrogen carbonate','500(i)':'Sodium carbonate','296':'Malic acid','334':'Tartaric acid','160c':'Paprika extract','621':'Monosodium glutamate','551':'Silicon dioxide'})
CODE = r"\d{3,4}(?:[ivx]+(?![a-z])|[a-z](?![a-z])|\s*\(\s*[ivx]+\s*\)|\s+[ivx]+\b)?"
TOKEN = re.compile(r"(?:(?:INS|E)\s*)?("+CODE+r")", re.I)
EXPLICIT = re.compile(r"\b(?:INS|E)\s*("+CODE+r")(?![\w.%])", re.I)
ROLE = re.compile(r"\b(?:acidulents?|acidity regulators?|emulsifiers?|preservatives?|colou?rs?|stabili[sz]ers?|antioxidants?|sweeteners?|raising agents?|leavening agents?|anti[- ]caking agents?|flavou?r enhancers?|thickeners?)\s*\(", re.I)

def normalize_code(value):
    m = TOKEN.fullmatch(value.strip())
    if not m: return None
    code = m[1].lower()
    code = re.sub(r'(?<=\d)\s*([ivx]+)$', r'(\1)', code)
    return 'INS '+re.sub(r'\s+', '', code)

def code_list(text):
    parts = [x.strip() for x in re.split(r',|\band\b', text, flags=re.I)]
    return bool(parts) and all(normalize_code(x) for x in parts)

def extract_additives(text):
    matches = [(m.start(), m[0], normalize_code(m[0])) for m in EXPLICIT.finditer(text)]
    # Bare codes require a functional heading or an explicit prefix in a list.
    for m in ROLE.finditer(text):
        start=m.end(); depth=1; end=start
        while end<len(text) and depth:
            depth += (text[end]=='(')-(text[end]==')'); end+=1
        body=text[start:end-1] if not depth else ''
        if code_list(body):
            for part in re.split(r',|\band\b', body, flags=re.I):
                if not EXPLICIT.fullmatch(part.strip()):
                    matches.append((start, m[0]+body+')', normalize_code(part)))
    for m in EXPLICIT.finditer(text):
        # Shared prefixes are only inherited inside a parenthesized list.
        if text[:m.start()].count("(") <= text[:m.start()].count(")"): continue
        tail=text[m.end():]
        for n in re.finditer(r',\s*('+CODE+r')(?=\s*(?:,|[)\]]|$))', tail, re.I):
            if tail[:n.start()].strip() and not code_list(tail[:n.start()].lstrip(', ')): break
            matches.append((m.end()+n.start(), text[m.start():m.end()+n.end()], normalize_code(n[1])))
    out=[]; seen=set()
    for _, evidence, code in sorted(matches, key=lambda x:x[0]):
        if code and code not in seen:
            seen.add(code); out.append({'code':code,'reference_name':REFERENCE.get(code[4:]),'evidence':evidence})
    return out

PERCENT = re.compile(r'\s*\(?\s*(\d+(?:\.\d+)?)\s*%\s*\)?')
ALLERGENS = {'milk':r'\b(?:milk|butter|whey|casein|milk solids)\b','peanut':r'\b(?:peanuts?|groundnuts?)\b','almond':r'\balmonds?\b','soy':r'\b(?:soy|soya|soybean)s?\b','oats':r'\boats?\b','wheat':r'\bwheat\b','egg':r'\beggs?\b','sesame':r'\bsesame\b','cashew':r'\bcashews?\b','crustacean':r'\b(?:prawns?|shrimps?|crabs?|lobsters?|crayfish|crustaceans?)\b','fish':r'\b(?:fish|anchov(?:y|ies)|salmon|tuna|cod|sardines?)\b','mollusc':r'\b(?:mollus[ck]s?|oysters?|mussels?|clams?|squid|octopus)\b','mustard':r'\bmustard\b','walnut':r'\bwalnuts?\b','hazelnut':r'\bhazelnuts?\b','pistachio':r'\bpistachios?\b'}

def split_items(text, recover=False):
    stack=[]; start=0; items=[]; pairs={')':'(',']':'[','}':'{'}
    for i,c in enumerate(text):
        if c in '([{': stack.append(c)
        elif c in pairs:
            if not stack or stack.pop()!=pairs[c]:
                if recover: return items
                raise ValueError('Unbalanced ingredient brackets')
        elif (c in ',;' or (c == '\n' and re.match(r'\s*Edible Vegetable Oil\b', text[i+1:], re.I) and text[start:i].strip()) or (c == '&' and not text[start:i].rstrip().endswith('-') and i > 0 and i+1 < len(text) and text[i-1].isspace() and text[i+1].isspace())) and not stack:
            if text[start:i].strip(): items.append(text[start:i].strip())
            start=i+1
    if stack:
        if recover: return items
        raise ValueError('Unbalanced ingredient brackets')
    if text[start:].strip(): items.append(text[start:].strip())
    return items

def parse_item(text, depth=0):
    node={'name':text,'percentage':None,'evidence':text,'children':[]}
    if depth>=8: return node
    # Expand a final balanced group only. Parentheses need list evidence;
    # preserve synonyms, descriptors and additive-code-only groups.
    group = None
    stack = []
    for i, char in enumerate(text):
        if char in '([':
            if not stack: start = i
            stack.append(char)
        elif char in ')]' and stack:
            stack.pop()
            if not stack and i == len(text)-1 and start > 0:
                body = text[start+1:i]
                parts = split_items(body)
                if text[start] == '[' or (len(parts) > 1 and not code_list(body)):
                    group = (text[:start].strip(), body)
    head=group[0] if group else text
    pct=PERCENT.search(head)
    if pct:
        node['percentage']=pct[1]+'%'
        head=(head[:pct.start()]+head[pct.end():]).strip()
    node['name']=head
    if group: node['children']=[parse_item(x,depth+1) for x in split_items(group[1])]
    return node

def process_ingredients(raw_text):
    result={'raw_text':raw_text,'cleaned_text':None,'status':'unknown','ingredients':[],'additives':[],'ingredient_allergen_mentions':[],'warnings':[]}
    if not isinstance(raw_text,str) or not raw_text.strip(): return result
    if len(raw_text)>20000:
        result['warnings'].append('Input exceeds parser limit'); return result
    text=re.sub(r'^\s*ingredients\s*[:˅]?\s*','',raw_text,flags=re.I).strip()
    # Explicit section boundaries only; do not guess where arbitrary OCR noise begins.
    boundary=re.search(r'\b(?:Allergen information|Allergen statement|Nutrition(?:al)? facts|Customer reviews|Storage instructions)\b',text,re.I)
    if boundary:
        text=text[:boundary.start()].rstrip(); result['warnings'].append('Trailing section excluded; original text retained')
    # Only remove a trailing certification fragment after a sentence boundary.
    # Require explicit certification/registration markers, not just digits.
    noise = re.search(r'\.\s+(?:(?:ISO\s*)?\d{4,5}\s+Cert(?:ification|ified|ificate)?\b|FSSAI\s+(?:Lic(?:ence|ense)?\.?\s*)?No\.?\s*\d)', text, re.I)
    if noise:
        text = text[:noise.start()].rstrip()
        result['warnings'].append('Trailing certification text excluded; original text retained')
    text = text.rstrip().removesuffix('.').rstrip()
    result['cleaned_text']=text
    if not text: return result
    try: result['ingredients']=[parse_item(x) for x in split_items(text)]
    except ValueError as exc:
        result['warnings'].append(str(exc))
        result['ingredients']=[parse_item(x) for x in split_items(text, recover=True)]
        # Do not inherit bare codes from a malformed group.
        result['additives']=[]
        seen=set()
        for match in EXPLICIT.finditer(text):
            code=normalize_code(match[0])
            if code and code not in seen:
                seen.add(code)
                result['additives'].append({'code':code,'reference_name':REFERENCE.get(code[4:]),'evidence':match[0]})
        for name,pattern in ALLERGENS.items():
            match=re.search(pattern,text,re.I)
            if match:
                result['ingredient_allergen_mentions'].append({'name':name,'evidence':match[0],'relation':'ingredient_text_mention'})
        if result['ingredients'] or result['additives'] or result['ingredient_allergen_mentions']:
            result['status']='partial'
        return result
    result['additives']=extract_additives(text)
    for name,pattern in ALLERGENS.items():
        for item in result['ingredients']:
            if re.search(pattern,item['evidence'],re.I):
                result['ingredient_allergen_mentions'].append({'name':name,'evidence':item['evidence'],'relation':'ingredient_text_mention'}); break
    result['status']='parsed' if result['ingredients'] else 'unknown'
    return result
