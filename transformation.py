import json
from dataclasses import dataclass
from fhir.resources.R4B.bundle import Bundle
from fhir.resources.R4B.allergyintolerance import AllergyIntolerance


CODIGOS_AUSENCIA_ALERGIA = {
    "716186003",  # No known allergy
    "429625007",  # No known food allergy
    "409137002",  # No known drug allergy
    "428607008",  # No known environmental allergy
}


def _remover_narrativa(obj):
    if isinstance(obj, dict):
        texto = obj.get("text")
        if isinstance(texto, dict) and "status" in texto:
            del obj["text"]
        for valor in obj.values():
            _remover_narrativa(valor)
    elif isinstance(obj, list):
        for item in obj:
            _remover_narrativa(item)


@dataclass
class AllergyCardData:
    name: str
    status: str
    recorded_date: str | None
    is_absence: bool = False


class IpsVisualizationMapper:
    def __init__(self, raw_json: str):
        data = json.loads(raw_json)
        _remover_narrativa(data)
        self.bundle = Bundle.model_validate(data)

    def _recursos_do_tipo(self, tipo):
        return [e.resource for e in self.bundle.entry if isinstance(e.resource, tipo)]

    def map_allergies(self) -> list[AllergyCardData]:
        cartoes = []
        for alergia in self._recursos_do_tipo(AllergyIntolerance):
            nome = self._extrair_nome(alergia.code)
            status = self._extrair_status(alergia.clinicalStatus)
            data_registro = str(alergia.recordedDate) if alergia.recordedDate else None
            ausencia = self._eh_ausencia(alergia.code)
            cartoes.append(AllergyCardData(
                name=nome,
                status=status,
                recorded_date=data_registro,
                is_absence=ausencia,
            ))
        return cartoes

    def _extrair_nome(self, code):
        if code is None:
            return "Alergia não especificada"
        if code.text:
            return code.text
        if code.coding:
            display = code.coding[0].display
            if display:
                return display
        return "Alergia não especificada"

    def _extrair_status(self, clinical_status):
        if clinical_status is None or not clinical_status.coding:
            return "Ativo"
        codigo = clinical_status.coding[0].code
        if codigo == "resolved":
            return "Resolvido"
        if codigo == "inactive":
            return "Inativo"
        return "Ativo"

    def _eh_ausencia(self, code) -> bool:
        if code is None or not code.coding:
            return False
        return any(c.code in CODIGOS_AUSENCIA_ALERGIA for c in code.coding)