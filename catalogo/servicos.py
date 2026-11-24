"""Consultas de produtos reutilizadas pelo catálogo, pelo estoque e pelas vendas."""

import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from django.db.models import TextChoices

from .models import Produto

_FONTES_CODIGO_BARRAS = (
    ("Open Food Facts", "https://world.openfoodfacts.org/api/v2/product/{codigo}.json"),
    (
        "Open Products Facts",
        "https://world.openproductsfacts.org/api/v2/product/{codigo}.json",
    ),
)
_CAMPOS_API_BARRAS = (
    "product_name,product_name_pt,generic_name,generic_name_pt,"
    "brands,categories,categories_tags,quantity"
)
_USER_AGENT_API = "LojinhaDAcomp/1.0 (https://github.com/dacomp-ufrgs)"

_TERMOS_NAO_ALIMENTICIOS = (
    "non food",
    "hygiene",
    "higiene",
    "personal care",
    "cuidado pessoal",
    "cosmetic",
    "cosmetico",
    "shampoo",
    "xampu",
    "condicionador",
    "conditioner",
    "sabonete",
    "soap",
    "desodorante",
    "deodorant",
    "creme dental",
    "pasta de dente",
    "toothpaste",
    "escova de dente",
    "toothbrush",
    "fio dental",
    "dental floss",
    "enxaguante",
    "mouthwash",
    "absorvente",
    "sanitary pad",
    "tampon",
    "preservativo",
    "condom",
    "camisinha",
    "lenco umedecido",
    "lenco de papel",
    "papel higienico",
    "toilet paper",
    "cotonete",
    "barbeador",
    "razor",
    "protetor solar",
    "sunscreen",
    "hidratante",
    "perfume",
    "cleaning",
    "limpeza",
    "detergent",
    "detergente",
    "desinfetante",
    "alvejante",
    "agua sanitaria",
    "esponja",
    "saco de lixo",
    "guardanapo",
    "napkin",
    "copo descartavel",
    "prato descartavel",
    "talher descartavel",
    "papel toalha",
    "paper towel",
    "papel aluminio",
    "filme pvc",
    "pilha",
    "bateria",
    "battery",
    "batteries",
    "isqueiro",
    "lighter",
    "fosforo",
    "vela",
    "candle",
    "stationery",
    "papelaria",
    "caneta",
    "lapis",
    "caderno",
    "notebook",
    "borracha",
    "cola escolar",
    "cola branca",
    "cola bastao",
    "fita adesiva",
    "pet food",
    "racao",
    "tobacco",
    "tabaco",
    "cigarro",
    "cigarette",
    "medicamento",
    "remedio",
    "medicine",
    "curativo",
    "alcool gel",
    "hand sanitizer",
)

# Regras específicas resolvem termos compostos/ambíguos antes das palavras genéricas
# (ex.: chá gelado -> bebida, biscoito salgado -> lanche, bala de café -> doce).
_REGRAS_ESPECIFICAS_CATEGORIA = (
    (
        Produto.Categoria.DOCE,
        (
            "bala de cafe",
            "doce de cafe",
            "chocolate com cafe",
            "chocolate ao cafe",
            "coffee candy",
            "coffee candies",
            "coffee chocolate",
            "pao de mel",
            "pe de moleque",
            "pacoca",
            "doce de amendoim",
            "peanut candy",
            "peanut candies",
            "pipoca doce",
            "sweet popcorn",
            "caramel popcorn",
            "ice cream",
            "sorvete",
            "picole",
            "gelato",
            "biscoito recheado",
            "bolacha recheada",
            "biscoito doce",
            "bolacha doce",
            "sweet biscuit",
            "sweet snack",
            "chocolate bar",
            "barra de chocolate",
            "creme de avela",
            "hazelnut spread",
            "chocolate spread",
            "doce de leite",
            "milk caramel",
            "chewing gum",
            "goma de mascar",
            "chiclete",
            "algodao doce",
            "cotton candy",
        ),
    ),
    (
        Produto.Categoria.BEBIDA,
        (
            "iced tea",
            "ice tea",
            "cha gelado",
            "cha pronto",
            "mate gelado",
            "achocolatado",
            "chocolate milk",
            "flavored milk",
            "dairy drink",
            "bebida lactea",
            "milkshake",
            "milk shake",
            "iogurte liquido",
            "drinking yogurt",
            "bebida de soja",
            "soy drink",
            "agua de coco",
            "coconut water",
            "agua tonica",
            "tonic water",
            "agua com gas",
            "sparkling water",
            "agua mineral",
            "aguas minerais",
            "mineral water",
            "spring water",
            "energy drink",
            "bebida energetica",
            "isotonic drink",
            "bebida isotonica",
            "sport drink",
            "soft drink",
            "carbonated drink",
            "sweetened beverage",
            "artificially sweetened beverage",
            "unsweetened beverage",
            "fruit juice",
            "suco de fruta",
            "bebida alcoolica",
            "alcoholic beverage",
            "cold brew",
        ),
    ),
    (
        Produto.Categoria.CAFE,
        (
            "chocolate quente",
            "hot chocolate",
            "cocoa and hot chocolate",
            "cappuccino",
            "capuccino",
            "espresso",
            "expresso",
            "latte",
            "macchiato",
            "mocha",
            "cafe com leite",
            "cafe soluvel",
            "instant coffee",
            "ground coffee",
            "roasted coffee",
            "coffee bean",
            "coffee capsule",
            "coffee pod",
            "capsula de cafe",
            "cafe em grao",
            "cafe moido",
            "cafe torrado",
            "cha em sache",
            "tea bag",
            "herbal tea",
            "green tea",
            "black tea",
            "chamomile tea",
            "erva mate",
            "chimarrao",
            "hot beverage",
        ),
    ),
    (
        Produto.Categoria.LANCHE,
        (
            "biscoito salgado",
            "bolacha salgada",
            "salty biscuit",
            "savory biscuit",
            "agua e sal",
            "cream cracker",
            "biscoito de polvilho",
            "pao de queijo",
            "paes de queijo",
            "cheese bread",
            "pao de forma",
            "sliced bread",
            "pao frances",
            "pao de hamburguer",
            "pao de hot dog",
            "torta salgada",
            "savory pie",
            "quiche",
            "salty snack",
            "savory snack",
            "potato chip",
            "potato crisp",
            "corn chip",
            "tortilla chip",
            "extruded snack",
            "instant noodle",
            "cup noodle",
            "macarrao instantaneo",
            "sopa instantanea",
            "instant soup",
            "hot dog",
            "cachorro quente",
            "sanduiche natural",
            "barra de proteina",
            "protein bar",
            "barra de cereal",
            "cereal bar",
            "granola bar",
            "mix de castanha",
            "trail mix",
            "salted nut",
            "roasted nut",
        ),
    ),
)

_REGRAS_GENERICAS_CATEGORIA = (
    (
        Produto.Categoria.CAFE,
        (
            "coffee",
            "cafe",
            "tea",
            "cha",
            "matcha",
            "terere",
            "coado",
            "descafeinado",
            "decaf",
        ),
    ),
    (
        Produto.Categoria.BEBIDA,
        (
            "beverage",
            "bebida",
            "drink",
            "soda",
            "refrigerante",
            "cola",
            "guarana",
            "water",
            "agua",
            "juice",
            "suco",
            "nectar",
            "refresco",
            "energetico",
            "isotonico",
            "isotonic",
            "smoothie",
            "vitamina",
            "kombucha",
            "milk",
            "leite",
            "beer",
            "cerveja",
            "chopp",
            "wine",
            "vinho",
            "cider",
            "cidra",
            "vodka",
            "whisky",
            "whiskey",
            "gin",
            "cachaca",
            "rum",
            "tequila",
            "licor",
            "liqueur",
            "cooler",
            "champagne",
            "espumante",
            "prosecco",
        ),
    ),
    (
        Produto.Categoria.DOCE,
        (
            "sweet",
            "doce",
            "chocolate",
            "cacao",
            "cacau",
            "candy",
            "candies",
            "bala",
            "bombom",
            "bonbon",
            "trufa",
            "truffle",
            "praline",
            "confectionery",
            "confeitaria",
            "gummy",
            "gummies",
            "marshmallow",
            "pirulito",
            "lollipop",
            "drops",
            "pastilha",
            "caramelo",
            "caramel",
            "toffee",
            "nougat",
            "torrone",
            "fudge",
            "brigadeiro",
            "beijinho",
            "cocada",
            "goiabada",
            "bananada",
            "maria mole",
            "suspiro",
            "pudim",
            "mousse",
            "gelatina",
            "jelly",
            "dessert",
            "sobremesa",
            "cookie",
            "wafer",
            "biscuit",
            "biscoito",
            "bolacha",
            "cake",
            "bolo",
            "brownie",
            "muffin",
            "cupcake",
            "donut",
            "doughnut",
            "rosquinha",
            "panetone",
            "panettone",
            "chocotone",
            "acai",
            "nutella",
            "ovomaltine",
            "alfajor",
            "churro",
        ),
    ),
    (
        Produto.Categoria.LANCHE,
        (
            "salty",
            "salgado",
            "salgadinho",
            "savory",
            "chip",
            "crisp",
            "cracker",
            "pretzel",
            "grissini",
            "torrada",
            "toast",
            "popcorn",
            "pipoca",
            "snack",
            "lanche",
            "sandwich",
            "sandwiches",
            "sanduiche",
            "wrap",
            "burger",
            "hamburger",
            "hamburguer",
            "pizza",
            "esfiha",
            "coxinha",
            "empada",
            "empadinha",
            "pastel",
            "quibe",
            "kibe",
            "croissant",
            "bread",
            "pao",
            "paes",
            "bisnaguinha",
            "focaccia",
            "bagel",
            "baguete",
            "baguette",
            "noodle",
            "miojo",
            "ramen",
            "lamen",
            "nut",
            "peanut",
            "amendoim",
            "castanha",
            "cashew",
            "pistachio",
            "pistache",
            "almond",
            "amendoa",
            "walnut",
            "noz",
            "nozes",
            "semente",
            "seed",
            "cheese",
            "queijo",
            "presunto",
            "ham",
            "salame",
            "salami",
            "mortadela",
            "atum",
            "tuna",
            "pate",
            "yogurt",
            "yoghurt",
            "iogurte",
            "appetizer",
            "aperitivo",
        ),
    ),
)


def _compilar_padrao_termos(termos):
    alternativas = []
    for termo in termos:
        partes = [re.escape(parte) for parte in termo.split()]
        alternativas.append(r"s?\s+".join(partes) + r"s?")
    return re.compile(rf"\b(?:{'|'.join(alternativas)})\b")


_PADRAO_NAO_ALIMENTICIOS = _compilar_padrao_termos(_TERMOS_NAO_ALIMENTICIOS)
_PADROES_ESPECIFICOS = tuple(
    (categoria, _compilar_padrao_termos(termos))
    for categoria, termos in _REGRAS_ESPECIFICAS_CATEGORIA
)
_PADROES_GENERICOS = tuple(
    (categoria, _compilar_padrao_termos(termos))
    for categoria, termos in _REGRAS_GENERICAS_CATEGORIA
)


class ErroConsultaCodigoBarras(Exception):
    """Erro ao consultar a API externa de código de barras."""


class PesquisarPor(TextChoices):
    NOME = "nome", "Nome"
    CODIGO = "codigo", "Código interno"
    CODIGO_BARRAS = "barras", "Código de barras"


def pesquisar_produtos(
    termo="", por=PesquisarPor.NOME, incluir_inativos=False, categoria=""
):
    produtos = Produto.objects.all()
    if not incluir_inativos:
        produtos = produtos.filter(ativo=True)
    if categoria:
        produtos = produtos.filter(categoria=categoria)

    termo = termo.strip()
    if not termo:
        return produtos
    if por == PesquisarPor.CODIGO:
        return produtos.filter(codigo__iexact=termo)
    if por == PesquisarPor.CODIGO_BARRAS:
        return produtos.filter(codigo_barras=termo)
    return produtos.filter(nome__icontains=termo)


def buscar_por_codigo(valor):
    """Identifica um item pelo código interno ou pelo código lido no leitor."""
    valor = valor.strip()
    if not valor:
        return None
    return (
        Produto.objects.filter(codigo__iexact=valor).first()
        or Produto.objects.filter(codigo_barras=valor).first()
    )


def _normalizar_texto_categoria(texto):
    sem_acentos = "".join(
        caractere
        for caractere in unicodedata.normalize("NFKD", texto.lower())
        if not unicodedata.combining(caractere)
    )
    sem_prefixo = re.sub(r"\b[a-z]{2,3}:", " ", sem_acentos)
    return re.sub(r"[^a-z0-9]+", " ", sem_prefixo).strip()


def _classificar_texto(texto):
    if not texto:
        return None
    if _PADRAO_NAO_ALIMENTICIOS.search(texto):
        return Produto.Categoria.OUTRO
    for padroes in (_PADROES_ESPECIFICOS, _PADROES_GENERICOS):
        for categoria, padrao in padroes:
            if padrao.search(texto):
                return categoria
    return None


def _inferir_categoria(produto_api):
    """Mapeia tags/categorias (e, em fallback, o nome) da API para `Produto.Categoria`."""
    partes_categorias = [
        *(produto_api.get("categories_tags") or []),
        produto_api.get("categories") or "",
    ]
    texto_categorias = _normalizar_texto_categoria(
        " ".join(str(p) for p in partes_categorias)
    )
    categoria = _classificar_texto(texto_categorias)
    if categoria is not None:
        return categoria

    partes_nome = [
        produto_api.get("product_name_pt") or "",
        produto_api.get("product_name") or "",
        produto_api.get("generic_name_pt") or "",
        produto_api.get("generic_name") or "",
    ]
    texto_nome = _normalizar_texto_categoria(" ".join(str(p) for p in partes_nome))
    return _classificar_texto(texto_nome) or Produto.Categoria.OUTRO


def _extrair_marca(produto_api):
    brands = (produto_api.get("brands") or "").strip()
    if not brands:
        return ""
    if len(brands) <= 60:
        return brands
    return brands.split(",")[0].strip()[:60]


def _extrair_dados_produto(produto_api, fonte):
    nome = (
        produto_api.get("product_name_pt")
        or produto_api.get("product_name")
        or produto_api.get("generic_name_pt")
        or produto_api.get("generic_name")
        or ""
    ).strip()
    quantidade = (produto_api.get("quantity") or "").strip()
    if nome and quantidade and quantidade.lower() not in nome.lower():
        combinado = f"{nome} {quantidade}"
        if len(combinado) <= 120:
            nome = combinado

    descricao = (
        produto_api.get("generic_name_pt") or produto_api.get("generic_name") or ""
    ).strip()
    if descricao.lower() == nome.lower():
        descricao = ""
    if not descricao and quantidade and quantidade.lower() not in nome.lower():
        descricao = quantidade

    return {
        "nome": nome[:120],
        "marca": _extrair_marca(produto_api),
        "categoria": _inferir_categoria(produto_api),
        "descricao": descricao,
        "fonte": fonte,
    }


def consultar_codigo_barras_externo(codigo_barras, timeout=5):
    """Consulta Open Food Facts / Open Products Facts pelo código de barras.

    Retorna um dicionário com os campos preenchíveis de `Produto` ou `None`
    quando o código não é encontrado. Lança `ErroConsultaCodigoBarras` em caso
    de falha de comunicação com as APIs externas.
    """
    codigo = (codigo_barras or "").strip()
    if not codigo.isdigit() or len(codigo) < 4:
        return None

    codigo_url = urllib.parse.quote(codigo, safe="")
    houve_falha = False
    for fonte, modelo_url in _FONTES_CODIGO_BARRAS:
        url = f"{modelo_url.format(codigo=codigo_url)}?fields={_CAMPOS_API_BARRAS}"
        requisicao = urllib.request.Request(
            url, headers={"User-Agent": _USER_AGENT_API}
        )
        try:
            with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
                payload = json.loads(resposta.read().decode("utf-8"))
        except urllib.error.HTTPError as erro:
            if erro.code == 404:
                continue
            houve_falha = True
            continue
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
            houve_falha = True
            continue

        if payload.get("status") == 1 and payload.get("product"):
            dados = _extrair_dados_produto(payload["product"], fonte)
            if any(dados[campo] for campo in ("nome", "marca", "descricao")):
                return dados

    if houve_falha:
        raise ErroConsultaCodigoBarras(
            "Não foi possível consultar a API de código de barras no momento."
        )
    return None
