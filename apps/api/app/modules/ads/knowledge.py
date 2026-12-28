"""O que se sabe de cada tipo de produto, para sugerir argumentos, dúvidas e cenas.

É conhecimento geral escrito aqui, não informação do anúncio: tudo o que sai deste arquivo é
mostrado como sugestão. As frases são perguntas, convites ou possibilidades. Nenhuma afirma
qualidade, resultado ou uso próprio; um teste passa todas pela verificação de alegações.
"""

import re
from dataclasses import dataclass

from app.core.types import fold


@dataclass(frozen=True)
class Demo:
    visual: str
    speech: str


@dataclass(frozen=True)
class Niche:
    key: str
    label: str
    words: str
    audience: tuple[str, ...]
    # Pergunta de abertura: a situação que o produto costuma resolver.
    problem: str
    benefits: tuple[str, ...]
    # (dúvida comum, o que conferir)
    doubts: tuple[tuple[str, str], ...]
    demos: tuple[Demo, ...]
    tags: tuple[str, ...]


@dataclass(frozen=True)
class Trait:
    """Característica reconhecida no nome do anúncio e o que ela costuma significar."""

    pattern: str
    label: str
    benefit: str


NICHES = (
    Niche(
        "audio",
        "Áudio",
        r"fones?|headphones?|headsets?|earbuds?|caixa de som|caixinha de som|soundbar|microfones?",
        ("quem ouve música no caminho", "quem faz chamadas durante o dia", "quem estuda ou joga"),
        "Quer ouvir as suas músicas sem complicação?",
        ("Pode acompanhar música, vídeos e chamadas ao longo do dia",),
        (
            ("a duração da bateria", "Veja o tempo informado no anúncio."),
            ("a compatibilidade", "Confira se funciona com o seu aparelho."),
        ),
        (
            Demo(
                "mãos tiram o produto da mesa e ligam o aparelho, com foco nos botões",
                "Repare nos botões e no encaixe.",
            ),
            Demo(
                "pessoa caminha em uma rua movimentada usando o produto, câmera acompanha de lado",
                "Imagine no seu caminho de todo dia.",
            ),
            Demo(
                "o produto ao lado do celular, na mesa de trabalho, com luz natural",
                "Do trabalho para o descanso.",
            ),
        ),
        ("fones", "musica", "tecnologia"),
    ),
    Niche(
        "celular",
        "Celulares e acessórios",
        r"celular(?:es)?|smartphones?|iphone|capinhas?|peliculas?|carregador(?:es)?|power ?bank|"
        r"cabo usb|suporte (?:de|para) celular|tripe",
        ("quem passa o dia com o celular", "quem trabalha fora de casa", "quem grava vídeos"),
        "O celular está com você o dia inteiro?",
        ("Pode facilitar o uso do celular na rotina",),
        (
            ("o modelo", "Confira se serve no seu aparelho."),
            ("o encaixe", "Veja as medidas e as fotos do anúncio."),
        ),
        (
            Demo(
                "mãos encaixam o produto no celular em um movimento, em primeiro plano",
                "Veja o encaixe de perto.",
            ),
            Demo(
                "celular em uso na mesa de um café, produto em destaque",
                "Pense na sua rotina fora de casa.",
            ),
            Demo(
                "produto visto de cima, ao lado de chaves e carteira",
                "Compare o tamanho com o que você já carrega.",
            ),
        ),
        ("celular", "acessorios", "tecnologia"),
    ),
    Niche(
        "informatica",
        "Informática",
        r"notebooks?|teclados?|mouses?|monitor(?:es)?|webcams?|ssd|pen ?drives?|roteador(?:es)?|"
        r"hub usb|mousepads?|impressoras?|gamer",
        ("quem trabalha em casa", "quem estuda no computador", "quem joga"),
        "Passa horas na frente do computador?",
        ("Pode deixar a mesa de trabalho mais prática",),
        (
            ("a compatibilidade", "Confira as entradas e o sistema do seu computador."),
            ("o espaço na mesa", "Veja as medidas no anúncio."),
        ),
        (
            Demo(
                "mesa de trabalho organizada, câmera se aproxima do produto em uso",
                "Veja como fica na mesa.",
            ),
            Demo("mãos usam o produto, com foco nos detalhes e nas teclas", "Repare nos detalhes."),
            Demo(
                "conexão do produto ao computador, em plano fechado",
                "Confira a conexão que ele usa.",
            ),
        ),
        ("homeoffice", "setup", "tecnologia"),
    ),
    Niche(
        "eletroportateis",
        "Eletroportáteis",
        r"air ?fryer|fritadeira|liquidificador|mixer|cafeteira|sanduicheira|batedeira|"
        r"aspirador|ventilador|umidificador|ferro de passar|panela eletrica|chaleira|espremedor",
        ("quem cozinha em casa", "quem tem pouco tempo", "quem está montando a casa"),
        "Falta tempo para dar conta da casa?",
        ("Pode simplificar uma tarefa do dia a dia",),
        (
            ("a voltagem", "Confira se é a da sua casa."),
            ("o tamanho", "Compare as medidas com o espaço que você tem."),
        ),
        (
            Demo(
                "bancada iluminada pela janela, mãos ligam o aparelho e ele começa a funcionar",
                "Veja o aparelho em ação.",
            ),
            Demo(
                "plano fechado dos controles e do acabamento, com reflexo suave",
                "Repare nos controles.",
            ),
            Demo(
                "o produto na bancada ao lado de objetos comuns, para dar escala",
                "Pense onde ele ficaria na sua casa.",
            ),
        ),
        ("casa", "utilidades", "cozinha"),
    ),
    Niche(
        "cozinha",
        "Cozinha",
        r"panelas?|frigideiras?|facas?|potes?|marmitas?|garrafas?|copos?|canecas?|talheres|"
        r"assadeiras?|escorredor|tabua|cozinha|squeeze",
        ("quem cozinha em casa", "quem leva comida ou bebida para o trabalho", "quem recebe gente"),
        "A cozinha pede uma ajuda no dia a dia?",
        ("Pode ajudar no preparo ou na organização das refeições",),
        (
            ("o tamanho", "Veja a capacidade e as medidas no anúncio."),
            ("a limpeza", "Confira se pode ir à lava-louças."),
        ),
        (
            Demo(
                "mãos usam o produto no preparo de uma receita, vapor e luz quente",
                "Imagine na sua próxima receita.",
            ),
            Demo(
                "plano fechado do material, com gotas de água escorrendo",
                "Olhe o material de perto.",
            ),
            Demo("o produto guardado em um armário organizado", "Pense também na hora de guardar."),
        ),
        ("cozinha", "casa", "utilidades"),
    ),
    Niche(
        "organizacao",
        "Organização e casa",
        r"organizador(?:es|a|as)?|prateleiras?|cabides?|caixa organizadora|sapateira|varal|"
        r"cestos?|gavetas?|ganchos?|tapetes?|cortinas?|lencol|lencois|toalhas?|travesseiros?|"
        r"edredom|almofadas?",
        ("quem quer a casa em ordem", "quem mora em espaço pequeno", "quem está de mudança"),
        "A bagunça volta sempre para o mesmo lugar?",
        ("Pode ajudar a aproveitar melhor o espaço",),
        (
            ("as medidas", "Meça o espaço antes de escolher."),
            ("o material", "Veja a descrição e as fotos."),
        ),
        (
            Demo(
                "ambiente desarrumado; corte para o mesmo lugar com o produto em uso",
                "Imagine este canto da sua casa.",
            ),
            Demo(
                "mãos posicionam o produto no lugar, plano fechado",
                "Veja como ele entra no espaço.",
            ),
            Demo("visão ampla do cômodo com o produto no centro", "Pense no conjunto."),
        ),
        ("organizacao", "casa", "decoracao"),
    ),
    Niche(
        "iluminacao",
        "Iluminação e decoração",
        r"luminarias?|abajur|lampadas?|fita (?:de )?led|quadros?|vasos?|espelhos?|decoracao|"
        r"ring light|refletor",
        ("quem está decorando a casa", "quem trabalha à noite", "quem grava em casa"),
        "Aquele canto da casa ainda está sem graça?",
        ("Pode mudar o clima de um ambiente",),
        (
            ("a instalação", "Veja como prende e que tomada usa."),
            ("o tamanho real", "Confira as medidas, não só a foto."),
        ),
        (
            Demo(
                "ambiente escuro; a luz se acende e revela o produto",
                "Repare no ambiente quando a luz muda.",
            ),
            Demo("plano fechado da textura e do acabamento", "Olhe o acabamento de perto."),
            Demo("sala completa com o produto em uso, câmera recua", "Imagine na sua sala."),
        ),
        ("decoracao", "iluminacao", "casa"),
    ),
    Niche(
        "beleza",
        "Beleza e cuidados",
        r"maquiagem|batom|base liquida|pincel|pinceis|serum|hidratante|perfumes?|shampoo|"
        r"condicionador|secador|chapinha|escova secadora|barbeador|aparador|skin ?care|"
        r"protetor solar|esmaltes?|creme",
        ("quem gosta de se cuidar", "quem se arruma com pressa", "quem procura um presente"),
        "Quer um momento de cuidado na sua rotina?",
        ("Pode entrar na sua rotina de cuidados",),
        (
            ("a composição", "Leia os ingredientes e as orientações do fabricante."),
            ("o tom ou o tipo indicado", "Veja as opções do anúncio."),
        ),
        (
            Demo(
                "o produto sobre bancada clara, luz suave, câmera desliza até o rótulo",
                "Leia o rótulo com calma.",
            ),
            Demo("mãos abrem o produto e mostram a textura", "Repare na textura."),
            Demo(
                "pessoa em frente ao espelho com o produto na mão, luz da manhã",
                "Imagine na sua rotina.",
            ),
        ),
        ("beleza", "autocuidado", "cuidados"),
    ),
    Niche(
        "calcados",
        "Calçados",
        r"tenis|sapatos?|sandalias?|chinelos?|botas?|sapatilhas?|sapatenis",
        ("quem anda bastante", "quem está renovando o guarda-roupa", "quem procura um presente"),
        "Procurando um par para o dia a dia?",
        ("Pode combinar com diferentes roupas",),
        (
            ("o tamanho", "Confira a tabela de medidas do anúncio."),
            ("a troca", "Leia a política de devolução antes de comprar."),
        ),
        (
            Demo(
                "passos em câmera lenta na calçada, foco no calçado", "Veja como fica no movimento."
            ),
            Demo(
                "o par gira sobre fundo neutro, luz lateral marca a textura",
                "Repare no solado e no acabamento.",
            ),
            Demo("pessoa amarra o calçado, plano fechado", "Olhe o ajuste."),
        ),
        ("calcados", "moda", "estilo"),
    ),
    Niche(
        "moda",
        "Moda e acessórios",
        r"camisetas?|camisas?|vestidos?|calcas?|bermudas?|shorts?|jaquetas?|moletom|blusas?|"
        r"saias?|cuecas?|calcinhas?|sutias?|meias?|bones?|bolsas?|mochilas?|carteiras?|cintos?|"
        r"relogios?|oculos|colar|brincos?|pulseiras?|legging|pijamas?",
        ("quem está renovando o guarda-roupa", "quem quer um visual novo", "quem dá presentes"),
        "Falta aquela peça no seu guarda-roupa?",
        ("Pode combinar com o que você já tem",),
        (
            ("o tamanho", "Confira a tabela de medidas do anúncio."),
            ("o tecido ou o material", "Leia a descrição e veja as fotos de perto."),
        ),
        (
            Demo(
                "pessoa caminha com o produto, câmera acompanha na altura do peito",
                "Veja o caimento em movimento.",
            ),
            Demo("plano fechado do tecido, das costuras e dos fechos", "Repare nas costuras."),
            Demo(
                "o produto em cabide ou mesa com outras peças neutras",
                "Pense no que você combinaria.",
            ),
        ),
        ("moda", "estilo", "look"),
    ),
    Niche(
        "fitness",
        "Esporte e fitness",
        r"halter(?:es)?|elastico|colchonete|yoga|corda de pular|academia|treino|bicicletas?|"
        r"esteira|joelheira|garrafa termica|whey|creatina|futebol|bola|natacao|camping|barraca",
        ("quem treina em casa", "quem está começando", "quem gosta de ar livre"),
        "Quer se mexer mais e não sabe por onde começar?",
        ("Pode fazer parte do seu treino ou passeio",),
        (
            ("a carga ou o tamanho", "Veja as medidas e os limites no anúncio."),
            ("o seu caso", "Se tiver restrição de saúde, fale com um profissional."),
        ),
        (
            Demo(
                "pessoa pega o produto e começa o exercício, luz da manhã",
                "Imagine no seu treino.",
            ),
            Demo("mãos seguram o produto, foco na textura e na pegada", "Repare na pegada."),
            Demo(
                "o produto no chão da sala, com espaço em volta",
                "Pense no espaço que você tem.",
            ),
        ),
        ("fitness", "treino", "esporte"),
    ),
    Niche(
        "infantil",
        "Bebês e crianças",
        r"bebes?|infantil|infantis|criancas?|brinquedos?|bonecas?|carrinho de bebe|mamadeiras?|"
        r"fraldas?|quebra ?cabeca|lego|blocos de montar|pelucia",
        ("quem tem criança em casa", "quem espera um bebê", "quem procura um presente"),
        "Procurando algo para os pequenos?",
        ("Pode entrar na hora de brincar ou de cuidar",),
        (
            ("a idade indicada", "Confira a faixa etária e o selo de segurança."),
            ("as peças pequenas", "Leia os avisos do fabricante."),
        ),
        (
            Demo(
                "o produto em um quarto claro, câmera na altura de uma criança",
                "Veja na altura de quem vai usar.",
            ),
            Demo("mãos de um adulto mostram os detalhes do produto", "Repare nos detalhes."),
            Demo("o produto sendo guardado em uma caixa", "Pense também na hora de guardar."),
        ),
        ("infantil", "criancas", "familia"),
    ),
    Niche(
        "pet",
        "Pets",
        r"pets?|cachorros?|caes|gatos?|racao|coleiras?|arranhador|comedouro|bebedouro pet|"
        r"areia (?:para|de) gato|caminha",
        ("quem tem cachorro", "quem tem gato", "quem adotou há pouco tempo"),
        "Tem um amigo de quatro patas em casa?",
        ("Pode ajudar na rotina com o seu pet",),
        (
            ("o tamanho", "Meça o seu pet antes de escolher."),
            ("o material", "Leia a descrição e os avisos."),
        ),
        (
            Demo(
                "um pet se aproxima do produto com curiosidade, câmera baixa",
                "Imagine a reação do seu pet.",
            ),
            Demo("mãos ajustam o produto, plano fechado", "Veja como se ajusta."),
            Demo("o produto em um canto da sala", "Pense onde ele ficaria."),
        ),
        ("pet", "cachorro", "gato"),
    ),
    Niche(
        "ferramentas",
        "Ferramentas",
        r"furadeira|parafusadeira|chaves? de fenda|jogo de chaves|martelo|serra|esmerilhadeira|"
        r"trena|alicates?|ferramentas?|lixadeira|solda|nivel a laser|compressor",
        ("quem faz reparos em casa", "quem trabalha com obra", "quem está montando a oficina"),
        "Aquele conserto está esperando há quanto tempo?",
        ("Pode ajudar em reparos e montagens",),
        (
            ("a voltagem ou a bateria", "Confira o que vem na caixa."),
            ("os acessórios", "Veja a lista de itens do anúncio."),
        ),
        (
            Demo(
                "mãos com luvas usam o produto em madeira, partículas no ar e luz lateral",
                "Veja em uma tarefa real.",
            ),
            Demo("plano fechado do encaixe e dos controles", "Repare no encaixe."),
            Demo("o produto e os acessórios alinhados na bancada", "Confira os itens da caixa."),
        ),
        ("ferramentas", "reparos", "oficina"),
    ),
    Niche(
        "automotivo",
        "Automotivo",
        r"carros?|automotiv[oa]s?|veicular|veicular(?:es)?|motos?|pneus?|calibrador|"
        r"som automotivo|capacetes?|para ?brisa|dash ?cam",
        ("quem dirige todo dia", "quem cuida do próprio carro", "quem viaja"),
        "Passa muito tempo no trânsito?",
        ("Pode ser útil no carro ou na moto",),
        (
            ("a compatibilidade", "Confira o modelo e o ano do seu veículo."),
            ("a instalação", "Veja se precisa de profissional."),
        ),
        (
            Demo(
                "interior do carro parado, mãos instalam o produto", "Veja onde ele fica no carro."
            ),
            Demo("plano fechado do acabamento, reflexo da cidade", "Repare no acabamento."),
            Demo(
                "carro estacionado, câmera se aproxima até o produto",
                "Pense no seu próximo trajeto.",
            ),
        ),
        ("carro", "automotivo", "acessorios"),
    ),
)

GENERIC = Niche(
    "geral",
    "",
    "",
    ("quem está pesquisando este tipo de produto", "quem procura um presente"),
    "Pesquisando antes de comprar?",
    ("Vale comparar com o que você precisa",),
    (
        ("as medidas", "Veja a descrição e as fotos do anúncio."),
        ("a troca", "Leia a política de devolução antes de comprar."),
    ),
    (
        Demo("mãos apresentam o produto para a câmera, fundo neutro", "Veja o produto de perto."),
        Demo("plano fechado da textura e do acabamento", "Repare no acabamento."),
        Demo("o produto em uso em um ambiente do dia a dia", "Imagine na sua rotina."),
    ),
    ("achadinhos", "compras"),
)

TRAITS = (
    Trait(r"bluetooth", "Bluetooth", "Conecta sem cabo a aparelhos compatíveis."),
    Trait(r"sem fio|wireless|tws", "Sem fio", "Menos cabo no caminho."),
    Trait(r"dobrave(?:l|is)", "Dobrável", "Ocupa menos espaço na hora de guardar."),
    Trait(r"portate(?:l|is)", "Portátil", "Dá para levar de um lugar para outro."),
    Trait(r"recarregave(?:l|is)", "Recarregável", "Dispensa trocar pilhas a cada uso."),
    Trait(r"usb[ -]?c|type[ -]?c|tipo[ -]?c", "USB-C", "Usa um conector comum hoje em dia."),
    Trait(r"ajustave(?:l|is)|regulave(?:l|is)", "Ajustável", "Você regula do seu jeito."),
    Trait(r"silencios[oa]s?", "Silencioso", "Uma opção para quem prefere menos barulho."),
    Trait(r"led", "LED", "Tem iluminação de LED."),
    Trait(r"(?:aco )?inox", "Aço inox", "Um material comum em utensílios de cozinha."),
    Trait(r"antiaderente", "Antiaderente", "Pensado para a comida grudar menos."),
    Trait(r"bivolt", "Bivolt", "Funciona nas duas voltagens."),
    Trait(r"digital", "Digital", "Os dados aparecem no visor."),
    Trait(r"termic[oa]s?", "Térmico", "Ajuda a manter a temperatura por mais tempo."),
    Trait(r"magnetic[oa]s?", "Magnético", "Prende por ímã."),
    Trait(r"impermeave(?:l|is)", "Impermeável", "Confira no anúncio o grau de proteção."),
    Trait(r"microfone", "Microfone", "Serve também para falar, não só ouvir."),
    Trait(r"cancelamento de ruido", "Cancelamento de ruído", "Pensado para locais com barulho."),
)


def _found(pattern: str, text: str) -> re.Match | None:
    # "sem microfone" e "não dobrável" dizem o contrário.
    return re.search(rf"(?<!sem )(?<!nao )\b(?:{pattern})\b", text)


def find_niche(name: str, category: str | None = None) -> Niche:
    """O tipo cujo termo aparece primeiro no nome; sem termo conhecido, o genérico."""
    if category:
        for niche in NICHES:
            if fold(niche.label) == fold(category):
                return niche
    text = fold(name)
    matches = [(match.start(), niche) for niche in NICHES if (match := _found(niche.words, text))]
    return min(matches, key=lambda pair: pair[0])[1] if matches else GENERIC


def find_traits(text: str) -> list[Trait]:
    folded = fold(text)
    return [trait for trait in TRAITS if _found(trait.pattern, folded)]
