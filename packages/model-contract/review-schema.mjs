// Exact R2.2 structured review schema, copied from the pinned Python driver.
export const reviewSchema={
  "type": "object",
  "properties": {
    "schemaVersion": {
      "type": "string",
      "const": "2.0"
    },
    "findings": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "summary": {
            "type": "string"
          },
          "evidence": {
            "type": "string"
          },
          "sourceReferences": {
            "type": "array",
            "items": {
              "type": "object",
              "properties": {
                "path": {
                  "type": "string"
                },
                "lineStart": {
                  "type": "integer",
                  "minimum": 1
                },
                "lineEnd": {
                  "type": "integer",
                  "minimum": 1
                }
              },
              "required": [
                "path",
                "lineStart",
                "lineEnd"
              ],
              "additionalProperties": false
            }
          },
          "testReferences": {
            "type": "array",
            "items": {
              "type": "string"
            }
          },
          "requirement": {
            "type": "string",
            "enum": [
              "R01",
              "R02",
              "R03",
              "R04",
              "R05"
            ]
          },
          "verdict": {
            "type": "string",
            "enum": [
              "pass",
              "fail",
              "uncertain"
            ]
          }
        },
        "required": [
          "summary",
          "evidence",
          "sourceReferences",
          "testReferences",
          "requirement",
          "verdict"
        ],
        "additionalProperties": false
      },
      "minItems": 5,
      "maxItems": 5
    },
    "observations": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "summary": {
            "type": "string"
          },
          "evidence": {
            "type": "string"
          },
          "sourceReferences": {
            "type": "array",
            "items": {
              "type": "object",
              "properties": {
                "path": {
                  "type": "string"
                },
                "lineStart": {
                  "type": "integer",
                  "minimum": 1
                },
                "lineEnd": {
                  "type": "integer",
                  "minimum": 1
                }
              },
              "required": [
                "path",
                "lineStart",
                "lineEnd"
              ],
              "additionalProperties": false
            }
          },
          "testReferences": {
            "type": "array",
            "items": {
              "type": "string"
            }
          }
        },
        "required": [
          "summary",
          "evidence",
          "sourceReferences",
          "testReferences"
        ],
        "additionalProperties": false
      }
    }
  },
  "required": [
    "schemaVersion",
    "findings",
    "observations"
  ],
  "additionalProperties": false
};
