import api from "./apiClient";

const schemaNames = [
  "GenericResponse",
  "GeneratedNotes",
  "FlashcardDeck",
  "Assessment",
  "MultiStepResponse",
];

function generate(schemaType, payload) {
  if (!schemaNames.includes(schemaType)) {
    throw new Error(`Unsupported response schema: ${schemaType}`);
  }
  return api.post(`/generate/${schemaType}/`, payload, { timeout: 120000 });
}

export const generateGenericResponse = (payload) => generate("GenericResponse", payload);
export const generateNotes = (payload) => generate("GeneratedNotes", payload);
export const generateFlashcards = (payload) => generate("FlashcardDeck", payload);
export const generateAssessment = (payload) => generate("Assessment", payload);
export const generateMultiStepResponse = (payload) => generate("MultiStepResponse", payload);

export const schemaGenerators = {
  GenericResponse: generateGenericResponse,
  GeneratedNotes: generateNotes,
  FlashcardDeck: generateFlashcards,
  Assessment: generateAssessment,
  MultiStepResponse: generateMultiStepResponse,
};
