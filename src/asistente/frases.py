"""Divide en frases un texto que llega a trozos (streaming).

El LLM nos da la respuesta en trozos pequeños ("Hola", ", se", "ñor. ¿Qué"...).
Para empezar a hablar cuanto antes, queremos mandar a la voz cada FRASE en
cuanto esté completa, sin esperar al resto de la respuesta.

¿Cuándo termina una frase? Cuando hay un . ! ? … seguido de un espacio.
El espacio es importante:
    "Son las 5.30"   -> el punto va seguido de "3": NO es final de frase
    "Hola. Hoy"      -> el punto va seguido de " ": SÍ es final de frase
Y hay excepciones: "Sr. García" tiene punto + espacio, pero es una abreviatura.
"""

FINALES = ".!?…"

# Palabras que suelen ir seguidas de punto sin terminar la frase (en minúscula)
ABREVIATURAS = {
    "sr", "sra", "srta", "dr", "dra", "d", "dña", "ud", "uds", "vd", "vds",
    "etc", "ej", "aprox", "núm", "nº", "pág", "av", "avda", "c", "st",
}  # fmt: skip


class DivisorFrases:
    """Acumula trozos de texto y devuelve las frases que se van completando.

    Uso:
        divisor = DivisorFrases()
        for trozo in respuesta_del_llm:
            for frase in divisor.alimentar(trozo):
                decir(frase)
        resto = divisor.vaciar()   # lo que quede al final (frase sin punto)
    """

    def __init__(self):
        self._pendiente = ""  # texto recibido que aún no forma una frase completa

    def alimentar(self, trozo: str) -> list[str]:
        """Añade un trozo y devuelve las frases que hayan quedado completas."""
        self._pendiente += trozo
        frases: list[str] = []
        inicio = 0

        # Recorremos hasta el PENÚLTIMO carácter, porque para decidir si un punto
        # es final de frase necesitamos ver el carácter siguiente. Si el punto es
        # lo último que ha llegado, esperamos al siguiente trozo para saberlo.
        for i in range(len(self._pendiente) - 1):
            actual = self._pendiente[i]
            siguiente = self._pendiente[i + 1]

            fin_de_frase = actual == "\n" or (
                actual in FINALES and siguiente.isspace() and not self._es_abreviatura(i)
            )
            if fin_de_frase:
                frase = self._pendiente[inicio : i + 1].strip()
                if frase:
                    frases.append(frase)
                inicio = i + 1

        self._pendiente = self._pendiente[inicio:]  # guardamos lo que sobra
        return frases

    def vaciar(self) -> str:
        """Devuelve el texto que quede pendiente y deja el divisor limpio."""
        resto = self._pendiente.strip()
        self._pendiente = ""
        return resto

    def _es_abreviatura(self, posicion_punto: int) -> bool:
        """¿La palabra justo antes de este punto es una abreviatura?"""
        if self._pendiente[posicion_punto] != ".":
            return False  # "!" y "?" nunca son abreviaturas
        # Retrocedemos desde el punto hasta encontrar un espacio: eso es la palabra
        inicio = posicion_punto
        while inicio > 0 and not self._pendiente[inicio - 1].isspace():
            inicio -= 1
        palabra = self._pendiente[inicio:posicion_punto].lower()
        # Una sola letra ("J. R. R. Tolkien") también cuenta como abreviatura
        return palabra in ABREVIATURAS or (len(palabra) == 1 and palabra.isalpha())
