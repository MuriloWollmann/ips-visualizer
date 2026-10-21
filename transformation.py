import json
from dataclasses import dataclass
from datetime import date, datetime
from fhir.resources.R4B.bundle import Bundle
from fhir.resources.R4B.allergyintolerance import AllergyIntolerance
from fhir.resources.R4B.condition import Condition
from fhir.resources.R4B.medication import Medication
from fhir.resources.R4B.medicationstatement import MedicationStatement
from fhir.resources.R4B.procedure import Procedure


CODIGOS_AUSENCIA_ALERGIA = {
    "716186003",  # No known allergy
    "429625007",  # No known food allergy
    "409137002",  # No known drug allergy
    "428607008",  # No known environmental allergy
}


# Códigos SNOMED CT que a exportação para IPS usa para cada modalidade
MODALIDADES_SNOMED = {
    "387713003": "Cirurgia",
    "367336001": "Quimioterapia",
    "76334006": "Imunoterapia",
    "33195004": "Radioterapia",
    "169413002": "Hormonioterapia",
}
MODALIDADE_OUTROS = "Outros procedimentos"
ORDEM_MODALIDADES = [
    "Cirurgia",
    "Quimioterapia",
    "Imunoterapia",
    "Radioterapia",
    "Hormonioterapia",
    MODALIDADE_OUTROS,
]

SITUACAO_DESCONHECIDA = "Situação desconhecida"

# MedicationStatement.status -> rótulo
SITUACAO_MEDICAMENTO = {
    "active": "Em uso",
    "intended": "Planejado",
    "completed": "Encerrado",
    "stopped": "Interrompido",
    "on-hold": "Em pausa",
}

# Procedure.status -> rótulo
SITUACAO_PROCEDIMENTO = {
    "preparation": "Planejado",
    "in-progress": "Em andamento",
    "completed": "Realizado",
    "stopped": "Interrompido",
    "on-hold": "Em pausa",
    "not-done": "Não realizado",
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


def _formatar_data(valor) -> str | None:
    if valor is None:
        return None
    try:
        return valor.strftime("%d/%m/%Y")
    except AttributeError:
        return str(valor)


def _para_data(valor) -> date | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


@dataclass
class AllergyCardData:
    name: str
    status: str
    recorded_date: str | None
    is_absence: bool = False


@dataclass
class MedicationTimelineData:
    name: str
    dosage: str | None
    start: date | None
    end: date | None
    situation: str  # Em uso, Planejado, Encerrado...


@dataclass
class ProcedureTimelineData:
    modality: str
    description: str
    start: date | None
    end: date | None
    is_period: bool  # True = performedPeriod; False = data única
    situation: str  # Planejado, Em andamento, Realizado...
    note: str | None


@dataclass
class ProblemCardData:
    name: str
    status: str


@dataclass
class DiagnosticCardData:
    cid_code: str
    description: str
    status: str
    staging: str | None
    onset_date: str | None
    note: str | None


class IpsVisualizationMapper:
    def __init__(self, raw_json: str):
        data = json.loads(raw_json)
        _remover_narrativa(data)
        self.bundle = Bundle.model_validate(data)

    def _entradas(self):
        return self.bundle.entry or []

    def _recursos_do_tipo(self, tipo):
        return [e.resource for e in self._entradas() if isinstance(e.resource, tipo)]

    # ---------- Alergias ----------

    def map_allergies(self) -> list[AllergyCardData]:
        cartoes = []
        for alergia in self._recursos_do_tipo(AllergyIntolerance):
            nome = self._extrair_nome(alergia.code, "Alergia não especificada")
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

    def _eh_ausencia(self, code) -> bool:
        if code is None or not code.coding:
            return False
        return any(c.code in CODIGOS_AUSENCIA_ALERGIA for c in code.coding)

    # ---------- Medicamentos ----------

    def map_medications(self) -> list[MedicationTimelineData]:
        itens = []
        for med in self._recursos_do_tipo(MedicationStatement):
            periodo = med.effectivePeriod
            inicio = _para_data(periodo.start) if periodo else None
            if inicio is None:
                inicio = _para_data(med.effectiveDateTime)
            fim = _para_data(periodo.end) if periodo else None
            dosagem = None
            if med.dosage and med.dosage[0].text:
                dosagem = med.dosage[0].text
            itens.append(MedicationTimelineData(
                name=self._extrair_nome_medicamento(med),
                dosage=dosagem,
                start=inicio,
                end=fim,
                situation=self._situacao_medicamento(med.status, fim),
            ))
        return itens

    def _situacao_medicamento(self, status, fim) -> str:
        if status:
            return SITUACAO_MEDICAMENTO.get(str(status), SITUACAO_DESCONHECIDA)
        return "Encerrado" if fim is not None else "Em uso"

    def _extrair_nome_medicamento(self, med) -> str:
        padrao = "Medicamento não especificado"
        if med.medicationCodeableConcept is not None:
            return self._extrair_nome(med.medicationCodeableConcept, padrao)
        referencia = med.medicationReference.reference if med.medicationReference else None
        if referencia:
            for entrada in self._entradas():
                recurso = entrada.resource
                if not isinstance(recurso, Medication):
                    continue
                if entrada.fullUrl == referencia or (
                    recurso.id and referencia.endswith(f"Medication/{recurso.id}")
                ):
                    return self._extrair_nome(recurso.code, padrao)
        return padrao

    # ---------- Procedimentos ----------

    def map_procedures(self) -> list[ProcedureTimelineData]:
        itens = []
        for proc in self._recursos_do_tipo(Procedure):
            periodo = proc.performedPeriod
            if periodo is not None:
                inicio = _para_data(periodo.start)
                fim = _para_data(periodo.end)
                eh_periodo = True
            else:
                inicio = _para_data(proc.performedDateTime)
                fim = None
                eh_periodo = False
            nota = proc.note[0].text if proc.note and proc.note[0].text else None
            itens.append(ProcedureTimelineData(
                modality=self._extrair_modalidade(proc.code),
                description=self._extrair_nome(proc.code, "Procedimento não especificado"),
                start=inicio,
                end=fim,
                is_period=eh_periodo,
                situation=self._situacao_procedimento(proc.status),
                note=nota,
            ))
        return itens

    def _situacao_procedimento(self, status) -> str:
        if not status:
            return SITUACAO_DESCONHECIDA
        return SITUACAO_PROCEDIMENTO.get(str(status), SITUACAO_DESCONHECIDA)

    def _extrair_modalidade(self, code) -> str:
        if code is not None and code.coding:
            for c in code.coding:
                if c.code in MODALIDADES_SNOMED:
                    return MODALIDADES_SNOMED[c.code]
        return MODALIDADE_OUTROS

    # ---------- Problemas e diagnósticos (ambos vêm de Condition) ----------

    def map_problems(self) -> list[ProblemCardData]:
        cartoes = []
        for condicao in self._recursos_do_tipo(Condition):
            if self._tem_cid(condicao):
                continue
            cartoes.append(ProblemCardData(
                name=self._extrair_nome(condicao.code, "Condição não especificada"),
                status=self._extrair_status(condicao.clinicalStatus),
            ))
        return cartoes

    def map_diagnostic_results(self) -> list[DiagnosticCardData]:
        cartoes = []
        for condicao in self._recursos_do_tipo(Condition):
            codigo_cid = self._extrair_cid(condicao)
            if codigo_cid is None:
                continue
            cartoes.append(DiagnosticCardData(
                cid_code=codigo_cid,
                description=self._extrair_nome(condicao.code, "Diagnóstico não especificado"),
                status=self._extrair_status(condicao.clinicalStatus),
                staging=self._extrair_estadiamento(condicao),
                onset_date=_formatar_data(condicao.onsetDateTime),
                note=self._extrair_nota(condicao),
            ))
        return cartoes

    def _extrair_cid(self, condicao) -> str | None:
        if condicao.code is None or not condicao.code.coding:
            return None
        for c in condicao.code.coding:
            if c.system and "icd-10" in c.system.lower() and c.code:
                return c.code
        return None

    def _tem_cid(self, condicao) -> bool:
        return self._extrair_cid(condicao) is not None

    def _extrair_estadiamento(self, condicao) -> str | None:
        if not condicao.stage:
            return None
        resumo = condicao.stage[0].summary
        if resumo is not None and resumo.text:
            return resumo.text
        return None

    def _extrair_nota(self, condicao) -> str | None:
        if not condicao.note:
            return None
        return condicao.note[0].text or None

    # ---------- Auxiliares compartilhados ----------

    def _extrair_nome(self, code, padrao: str) -> str:
        if code is None:
            return padrao
        if code.text:
            return code.text
        if code.coding:
            display = code.coding[0].display
            if display:
                return display
        return padrao

    def _extrair_status(self, clinical_status):
        if clinical_status is None or not clinical_status.coding:
            return "Ativo"
        codigo = clinical_status.coding[0].code
        if codigo == "resolved":
            return "Resolvido"
        if codigo == "inactive":
            return "Inativo"
        return "Ativo"