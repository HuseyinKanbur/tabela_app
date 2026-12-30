app_name = "tabela_app"
app_title = "Tabela"
app_publisher = "Tabela"
app_description = "Tabela atölyesi için üretim takibi"
app_email = "info@example.com"
app_license = "mit"
required_apps = ["erpnext"]

before_install = "tabela_app.install.before_install"
after_install = "tabela_app.install.after_install"
after_migrate = "tabela_app.install.after_migrate"
scheduler_events = {"daily": ["tabela_app.tabela.planlama.planla"]}

_isi = "tabela_app.tabela.doctype.tabela_isi.tabela_isi"
doc_events = {
	"Sales Order": {
		"on_submit": f"{_isi}.siparisten_olustur",
		"on_cancel": f"{_isi}.siparis_iptal",
	}
}
