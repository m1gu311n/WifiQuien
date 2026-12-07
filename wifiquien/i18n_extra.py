"""Catalán, gallego, euskera y portugués: traducción de la navegación, los botones y los textos principales.

Cobertura parcial: lo que no está aquí se muestra en español. Se agradecen correcciones de hablantes nativos.
"""

from __future__ import annotations

# español -> (català, galego, euskara, português)
_T: dict[str, tuple[str, str, str, str]] = {
    # secciones y navegación
    "INICIO": ("INICI", "INICIO", "HASIERA", "INÍCIO"),
    "MI RED": ("LA MEVA XARXA", "A MIÑA REDE", "NIRE SAREA", "A MINHA REDE"),
    "MONITORIZACIÓN": ("MONITORATGE", "MONITORIZACIÓN", "MONITORIZAZIOA", "MONITORIZAÇÃO"),
    "SEGURIDAD": ("SEGURETAT", "SEGURIDADE", "SEGURTASUNA", "SEGURANÇA"),
    "SISTEMA": ("SISTEMA", "SISTEMA", "SISTEMA", "SISTEMA"),
    "Panel de control": ("Tauler de control", "Panel de control", "Kontrol-panela", "Painel de controlo"),
    "Dispositivos": ("Dispositius", "Dispositivos", "Gailuak", "Dispositivos"),
    "Mapa de red": ("Mapa de la xarxa", "Mapa da rede", "Sare-mapa", "Mapa da rede"),
    "Historial": ("Historial", "Historial", "Historia", "Histórico"),
    "Presencia": ("Presència", "Presenza", "Presentzia", "Presença"),
    "Personas": ("Persones", "Persoas", "Pertsonak", "Pessoas"),
    "Calidad del wifi": ("Qualitat del wifi", "Calidade da wifi", "Wifiaren kalitatea", "Qualidade do wi-fi"),
    "Velocidad y cortes": ("Velocitat i talls", "Velocidade e cortes", "Abiadura eta etenak", "Velocidade e quebras"),
    "Monitor de tráfico": ("Monitor de trànsit", "Monitor de tráfico", "Trafiko-monitorea", "Monitor de tráfego"),
    "Detector de intrusos": ("Detector d'intrusos", "Detector de intrusos", "Intrusoen detektagailua",
                             "Detetor de intrusos"),
    "Auditoría de seguridad": ("Auditoria de seguretat", "Auditoría de seguridade", "Segurtasun-auditoria",
                               "Auditoria de segurança"),
    "Alertas": ("Alertes", "Alertas", "Alertak", "Alertas"),
    "Control de acceso": ("Control d'accés", "Control de acceso", "Sarbide-kontrola", "Controlo de acesso"),
    "Router": ("Router", "Router", "Bideratzailea", "Router"),
    "Aprender": ("Aprendre", "Aprender", "Ikasi", "Aprender"),
    "Ajustes": ("Configuració", "Axustes", "Ezarpenak", "Definições"),
    # barra superior y botones
    "Escanear ahora": ("Escaneja ara", "Escanear agora", "Eskaneatu orain", "Analisar agora"),
    "Escaneando tu red…": ("S'està escanejant la xarxa…", "Escaneando a túa rede…", "Zure sarea eskaneatzen…",
                           "A analisar a tua rede…"),
    "Buscando tu red…": ("S'està cercant la xarxa…", "Buscando a túa rede…", "Zure sarea bilatzen…",
                         "A procurar a tua rede…"),
    "Buscar (Ctrl+K)": ("Cerca (Ctrl+K)", "Buscar (Ctrl+K)", "Bilatu (Ctrl+K)", "Pesquisar (Ctrl+K)"),
    "Abrir WifiQuién": ("Obre WifiQuién", "Abrir WifiQuién", "Ireki WifiQuién", "Abrir WifiQuién"),
    "Salir": ("Surt", "Saír", "Irten", "Sair"),
    "Guardar": ("Desa", "Gardar", "Gorde", "Guardar"),
    "Cancelar": ("Cancel·la", "Cancelar", "Utzi", "Cancelar"),
    "Cerrar": ("Tanca", "Pechar", "Itxi", "Fechar"),
    "Copiar": ("Copia", "Copiar", "Kopiatu", "Copiar"),
    "Exportar CSV": ("Exporta CSV", "Exportar CSV", "Esportatu CSV", "Exportar CSV"),
    "Siguiente →": ("Següent →", "Seguinte →", "Hurrengoa →", "Seguinte →"),
    "← Anterior": ("← Anterior", "← Anterior", "← Aurrekoa", "← Anterior"),
    "Empezar": ("Comença", "Comezar", "Hasi", "Começar"),
    "Comprobar ahora": ("Comprova ara", "Comprobar agora", "Egiaztatu orain", "Verificar agora"),
    "Volver a medir": ("Torna a mesurar", "Volver medir", "Neurtu berriro", "Voltar a medir"),
    "Hacer test de velocidad": ("Fes un test de velocitat", "Facer test de velocidade", "Egin abiadura-proba",
                                "Fazer teste de velocidade"),
    # palabras comunes
    "Nombre": ("Nom", "Nome", "Izena", "Nome"),
    "Tipo": ("Tipus", "Tipo", "Mota", "Tipo"),
    "Fabricante": ("Fabricant", "Fabricante", "Fabrikatzailea", "Fabricante"),
    "Estado": ("Estat", "Estado", "Egoera", "Estado"),
    "Conocido": ("Conegut", "Coñecido", "Ezaguna", "Conhecido"),
    "Desconocido": ("Desconegut", "Descoñecido", "Ezezaguna", "Desconhecido"),
    "Nuevo": ("Nou", "Novo", "Berria", "Novo"),
    "Cuándo": ("Quan", "Cando", "Noiz", "Quando"),
    "Qué pasó": ("Què va passar", "Que pasou", "Zer gertatu zen", "O que aconteceu"),
    "Aparato": ("Aparell", "Aparello", "Gailua", "Aparelho"),
    "Señal": ("Senyal", "Sinal", "Seinalea", "Sinal"),
    "Banda": ("Banda", "Banda", "Banda", "Banda"),
    "Canal": ("Canal", "Canle", "Kanala", "Canal"),
    "Bajada": ("Baixada", "Baixada", "Jaitsiera", "Download"),
    "Subida": ("Pujada", "Subida", "Igoera", "Upload"),
    "Latencia": ("Latència", "Latencia", "Latentzia", "Latência"),
    "Idioma": ("Idioma", "Idioma", "Hizkuntza", "Idioma"),
    "Idioma:": ("Idioma:", "Idioma:", "Hizkuntza:", "Idioma:"),
    "Apariencia": ("Aparença", "Aparencia", "Itxura", "Aparência"),
    "Claro": ("Clar", "Claro", "Argia", "Claro"),
    "Oscuro": ("Fosc", "Escuro", "Iluna", "Escuro"),
    "Privacidad": ("Privadesa", "Privacidade", "Pribatutasuna", "Privacidade"),
    "Integraciones": ("Integracions", "Integracións", "Integrazioak", "Integrações"),
    "Este equipo": ("Aquest equip", "Este equipo", "Ordenagailu hau", "Este computador"),
    "Funciona": ("Funciona", "Funciona", "Badabil", "Funciona"),
    "Caído": ("Caigut", "Caído", "Erorita", "Em baixo"),
    "Todo va bien: router e Internet responden.": (
        "Tot va bé: el router i Internet responen.", "Todo vai ben: o router e Internet responden.",
        "Dena ondo: bideratzaileak eta Internetek erantzuten dute.", "Está tudo bem: o router e a Internet respondem."),
    "Modo laboratorio": ("Mode laboratori", "Modo laboratorio", "Laborategi modua", "Modo laboratório"),
    "Analizar captura": ("Analitza una captura", "Analizar captura", "Kaptura aztertu", "Analisar captura"),
    "Modo profesor": ("Mode professor", "Modo profesor", "Irakasle modua", "Modo professor"),
    "Bienvenida": ("Benvinguda", "Benvida", "Ongi etorri", "Boas-vindas"),
    "Calidad de la línea": ("Qualitat de la línia", "Calidade da liña", "Linearen kalitatea", "Qualidade da linha"),
    "Seguridad del wifi": ("Seguretat del wifi", "Seguridade da wifi", "Wifiaren segurtasuna", "Segurança do wi-fi"),
}

LANGS = {"ca": 0, "gl": 1, "eu": 2, "pt": 3}
NAMES = {"ca": "Català", "gl": "Galego", "eu": "Euskara", "pt": "Português"}

CATALOGS: dict[str, dict[str, str]] = {code: {es: tr[i] for es, tr in _T.items()} for code, i in LANGS.items()}
