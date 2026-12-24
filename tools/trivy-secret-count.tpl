{{- range . }}
{{- if .Secrets }}
{{ printf "Secret findings: %d\n" (len .Secrets) }}
{{- end }}
{{- end }}
