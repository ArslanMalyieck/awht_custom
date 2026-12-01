# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class ItemImportFile(Document):
	pass
# myapp/myapp/doctype/item_import_file/item_import_file.py
import frappe
import pandas as pd
from frappe.utils import flt, now_datetime
from frappe import _

@frappe.whitelist()
def enqueue_import(docname):
	"""Called by client/button — enqueue the processing job so it runs in background."""
	doc = frappe.get_doc("Item Import File", docname)
	doc.check_permission("write")
	if doc.status in ("Queued", "Processing"):
		frappe.throw(_("This import is already queued or processing."))
	doc.db_set("status", "Queued")
	frappe.enqueue(
		"awht_custom.awht_custom.doctype.item_import_file.item_import_file.process_file",
		queue="long",
		timeout=600000,
		job_name=f"process_item_import_{docname}",
		kwargs={"docname": docname},
	)
	return {"message": "Queued"}

def publish_progress(docname, progress, message=None):
	"""Publish realtime progress to front-end channel for this doc."""
	payload = {
		"progress": progress,
		"message": message,
		"docname": docname
	}
	# channel name = doctype-docname
	frappe.publish_realtime('item_import_progress', payload, user=frappe.session.user)

def process_file(docname):
	"""
	Actual background job. Reads the file, loops rows,
	creates items, stock entries, logs errors, writes error excel and attaches it to the doc.
	"""
	doc = frappe.get_doc("Item Import File", docname)
	try:
		doc.db_set("status", "Processing")
		file_url = doc.file
		if not file_url:
			raise frappe.ValidationError(_("No file attached."))

		# Get file path from File table
		file_doc = frappe.get_doc("File", {"file_url": file_url}) if file_url.startswith("/private") or file_url.startswith("/files") else None
		# fallback: try by file name
		if not file_doc:
			file_doc = frappe.db.get_all("File", filters={"file_name": ("like", "%"+file_url.split("/")[-1])}, limit=1)
			if file_doc:
				file_doc = frappe.get_doc("File", file_doc[0].name)
			else:
				file_doc = None

		if file_doc:
			path = frappe.get_site_path("public", file_doc.file_url.split("/public/")[-1]) if "/public/" in file_doc.file_url else frappe.get_site_path("private", file_doc.file_url.split("/private/")[-1])
		else:
			# if file_url is an absolute path or url, attempt using it directly
			path = file_url

		# Read CSV trying multiple encodings (our inspection found latin1 common)
		encodings = ["utf-8", "latin1", "cp1256", "cp1252", "utf-16"]
		df = None
		for enc in encodings:
			try:
				df = pd.read_csv(path, encoding=enc)
				break
			except Exception:
				continue
		if df is None:
			raise frappe.ValidationError(_("Could not read file with supported encodings."))

		total = len(df)
		doc.db_set("total_rows", total)
		processed = 0
		success = 0
		errors = []

		# define mapping of columns (try to be robust to column names)
		# Prefer exact names found in your file
		def get_col(row, keys):
			for k in keys:
				if k in row:
					return row[k]
			return None

		# Suggested column keys (from the CSV you uploaded)
		ITEM_CODE_KEYS = ["Item Code", "item_code", "Item Code "]
		ITEM_NAME_KEYS = ["Item Name", "item_name", "Item Name "]
		VAL_KEYS = ["cost price", "valuation_rate", "Cost Price", "valuation rate"]
		QTY_KEYS = ["qty", "Qty", "Quantity", "quantity"]
		BRANCH_KEYS = ["Branch", "branch"]
		UOM_KEYS = ["Default Unit of Measure", "UOM", "Unit"]

		# default settings
		default_warehouse = "Stores - AWH"
		company = frappe.defaults.get_global_default("company")

		for idx, row in df.iterrows():
			processed += 1
			progress_pct = int(processed / total * 100)
			try:
				# robust lookup
				item_code = None
				for k in ITEM_CODE_KEYS:
					if k in df.columns:
						item_code = row[k]
						break
				item_name = None
				for k in ITEM_NAME_KEYS:
					if k in df.columns:
						item_name = row[k]
						break
				valuation_rate = None
				for k in VAL_KEYS:
					if k in df.columns:
						valuation_rate = row[k]
						break
				qty = 0
				for k in QTY_KEYS:
					if k in df.columns:
						qty = row[k]
						break
				branch = None
				for k in BRANCH_KEYS:
					if k in df.columns:
						branch = row[k]
						break
				uom = None
				for k in UOM_KEYS:
					if k in df.columns:
						uom = row[k]
						break

				# normalise
				item_code = str(item_code).strip() if item_code is not None and not (pd.isna(item_code)) else None
				item_name = str(item_name).strip() if item_name is not None and not (pd.isna(item_name)) else None
				valuation_rate = flt(valuation_rate)
				qty = flt(qty)
				uom = uom if uom and not pd.isna(uom) else "Nos"

				if not item_code or not item_name:
					raise Exception("Missing item_code or item_name")

				# Fix duplicate item codes: if exists and name differs, append -1 -2 ...
				final_code = item_code
				if frappe.db.exists("Item", final_code):
					existing_name = frappe.db.get_value("Item", final_code, "item_name")
					if existing_name != item_name:
						suffix = 1
						candidate = f"{item_code}-{suffix}"
						while frappe.db.exists("Item", candidate):
							suffix += 1
							candidate = f"{item_code}-{suffix}"
						final_code = candidate

				# Create Item if not exists
				if not frappe.db.exists("Item", final_code):
					allow_zero_val = 1 if valuation_rate == 0 else 0
					allow_negative_val = 1 if valuation_rate < 0 else 0

					item_doc = frappe.get_doc({
						"doctype": "Item",
						"item_code": final_code,
						"item_name": item_name,
						"item_group": row.get("Item Group") or "All Item Groups",
						"stock_uom": uom,
						"is_stock_item": 1,
						# map custom branch if Item has field `branch`
						"branch": branch if hasattr(frappe.get_meta("Item").fields, "branch") or frappe.db.has_column("tabItem", "branch") else None,
						# allow zero/negative valuation flags if fields exist in Item
					})
					# set valuation_rate if Item has that field (not always recommended, but we'll set override fields)
					try:
						if frappe.db.has_column("tabItem", "valuation_rate"):
							item_doc.valuation_rate = flt(valuation_rate)
					except Exception:
						pass

					item_doc.insert(ignore_permissions=True)
					item_doc.save()
					frappe.db.commit()

				# create stock entry for qty (Material Receipt)
				if qty and qty != 0:
					se = frappe.new_doc("Stock Entry")
					se.stock_entry_type = "Material Receipt"
					se.to_warehouse = default_warehouse
					se.company = company
					se.append("items", {
						"item_code": final_code,
						"qty": qty,
						"t_warehouse": default_warehouse,
						"basic_rate": flt(valuation_rate),
						"uom": uom,
						"branch": branch
					})
					# flags to allow posting of zero/negative valuations if required
					se.flags.ignore_permissions = True
					# optionally ignore mandatory/validate depending on your setup:
					se.insert()
					# submit — if negative valuation or validations block, wrap submit in try/except
					try:
						se.submit()
					except Exception as e:
						# try saving instead of submitting and log the error
						frappe.log_error(f"Stock Entry submit failed for {final_code}: {e}")
						# optionally: set se.docstatus = 1 (not recommended)
						# we log as error and continue
						raise

				success += 1
				# publish progress intermittently
				if processed % 10 == 0 or processed == total:
					publish_progress(docname, progress_pct, f"Processed {processed}/{total}")
			except Exception as e:
				# capture row and exception
				err = {
					"row_index": int(idx),
					"row_data": row.to_dict(),
					"error": str(e)
				}
				errors.append(err)
			finally:
				doc.db_set("processed_rows", processed)
				doc.db_set("success_count", success)
				doc.db_set("error_count", len(errors))

		# write error file if any
		if errors:
			# convert errors list to dataframe: include original row columns + error message
			error_rows = []
			for e in errors:
				d = e.get("row_data", {})
				d["error"] = e.get("error")
				error_rows.append(d)
			err_df = pd.DataFrame(error_rows)
			# save to excel in /private/files so Frappe can serve it
			fname = f"item_import_errors_{docname.replace(' ','_')}_{now_datetime().strftime('%Y%m%d%H%M%S')}.xlsx"
			tmp_path = frappe.get_site_path("public", "files", fname)
			err_df.to_excel(tmp_path, index=False)
			# attach the file to the File table
			file_doc = frappe.get_doc({
				"doctype": "File",
				"file_name": fname,
				"is_private": 0,
				"file_url": f"/files/{fname}"
			})
			file_doc.insert()
			# update doc.error_file (Attach expects a file name or url)
			doc.db_set("error_file", f"/files/{fname}")

		doc.db_set("status", "Completed")
		publish_progress(docname, 100, "Completed")

	except Exception as exc:
		frappe.log_error(title=f"Item Import Processing Failed: {docname}", message=str(exc))
		doc.db_set("status", "Failed")
		doc.db_set("log", str(exc))
		publish_progress(docname, 0, f"Failed: {exc}")
		raise
