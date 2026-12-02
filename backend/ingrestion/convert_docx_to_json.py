import os
import sys
import re
import json
from pathlib import Path
import docx2txt

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

def clean_text(text):
    if not text:
        return ""
    text = re.sub(r'[\r\t\f\v]+', ' ', text)
    text = re.sub(r' +', ' ', text)
    return text.strip()

def parse_docx_to_json(docx_path):
    file_name = os.path.basename(docx_path)
    raw_text = docx2txt.process(docx_path)
    
    raw_lines = raw_text.split('\n')
    lines = [clean_text(l) for l in raw_lines if clean_text(l)]

    # 1. Trích xuất metadata văn bản
    doc_id = ""
    doc_type = ""
    doc_title = ""
    issuing_body = ""
    promulgation_date = ""
    effective_date = ""
    preamble = []

    # Trích xuất số hiệu
    for l in lines[:25]:
        m_so = re.search(r'(?:Số|Luật số):\s*([^\s,;]+)', l, re.IGNORECASE)
        if m_so:
            doc_id = m_so.group(1).strip()
            break
    if not doc_id:
        m_fn = re.search(r'(\d+_\d+_[A-Z0-9\-]+)', file_name)
        if m_fn:
            doc_id = m_fn.group(1).replace('_', '/')

    # Trích xuất loại văn bản
    for l in lines[:25]:
        if re.match(r'^(LUẬT|NGHỊ ĐỊNH|THÔNG TƯ|QUYẾT ĐỊNH)$', l, re.IGNORECASE):
            doc_type = l.upper()
            break
        elif re.match(r'^(LUẬT|NGHỊ ĐỊNH|THÔNG TƯ)\s+', l, re.IGNORECASE) and not doc_type:
            m = re.match(r'^(LUẬT|NGHỊ ĐỊNH|THÔNG TƯ)', l, re.IGNORECASE)
            doc_type = m.group(1).upper()

    # Trích xuất tên / trích yếu văn bản
    title_parts = []
    found_type = False
    for l in lines[:30]:
        if doc_type and l.upper() == doc_type:
            found_type = True
            continue
        if found_type:
            if re.match(r'^(Căn cứ|Chương|Điều|PHỤ LỤC|Quốc hội ban hành|Chính phủ ban hành)', l, re.IGNORECASE):
                break
            title_parts.append(l)
    doc_title = " ".join(title_parts).strip()
    if not doc_title:
        doc_title = f"{doc_type} số {doc_id}"

    full_title = f"{doc_type} {doc_title}".strip()

    # Trích xuất cơ quan ban hành
    header_block = " ".join(lines[:45])
    if "Quốc hội ban hành" in header_block or "QUỐC HỘI" in header_block or "Luật số" in header_block:
        issuing_body = "Quốc hội"
    elif "Chính phủ ban hành" in header_block or "CHÍNH PHỦ" in header_block or "NĐ-CP" in doc_id:
        issuing_body = "Chính phủ"
    elif "Bộ Tài chính ban hành" in header_block or "BỘ TÀI CHÍNH" in header_block or "TT-BTC" in doc_id:
        issuing_body = "Bộ Tài chính"
    else:
        issuing_body = "Cơ quan nhà nước có thẩm quyền"

    # Trích xuất ngày ban hành
    m_date = re.search(r'ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})', header_block, re.IGNORECASE)
    if m_date:
        promulgation_date = f"{m_date.group(1).zfill(2)}/{m_date.group(2).zfill(2)}/{m_date.group(3)}"

    # Căn cứ pháp lý
    for l in lines[:50]:
        if l.startswith("Căn cứ ") or l.startswith("Theo đề nghị "):
            preamble.append(l)

    # 2. Phân tích cấu trúc chi tiết
    articles = []
    appendices = []

    current_chapter = ""
    current_section = ""
    in_appendix = False

    i = 0
    total_lines = len(lines)
    clean_doc_prefix = re.sub(r'[^a-zA-Z0-9]', '_', doc_id.lower()).strip('_')

    while i < total_lines:
        line = lines[i]

        # Kiểm tra Phụ lục
        if re.match(r'^(PHỤ LỤC|Phụ lục)\s*([IVXLCDM\d]*)', line, re.IGNORECASE):
            in_appendix = True
            appendix_name = line
            appendix_lines = []
            i += 1
            while i < total_lines:
                if re.match(r'^(PHỤ LỤC|Phụ lục)\s+([IVXLCDM\d]+)$', lines[i], re.IGNORECASE):
                    break
                appendix_lines.append(lines[i])
                i += 1
            
            # Phân tích biểu mẫu trong phụ lục
            forms = []
            form_cur = None
            for apl in appendix_lines:
                m_form = re.match(r'^(Mẫu số\s+\d+[\w]*)', apl, re.IGNORECASE)
                if m_form:
                    if form_cur:
                        forms.append(form_cur)
                    form_cur = {
                        "form_code": m_form.group(1),
                        "form_title": apl,
                        "content_lines": []
                    }
                else:
                    if form_cur:
                        if form_cur["form_title"] == form_cur["form_code"] and not apl.startswith("Mẫu số"):
                            form_cur["form_title"] = f"{form_cur['form_code']}: {apl}"
                        form_cur["content_lines"].append(apl)
            if form_cur:
                forms.append(form_cur)

            appendix_entry = {
                "appendix_title": appendix_name,
                "forms_count": len(forms),
                "forms": [{
                    "form_code": f["form_code"],
                    "form_title": f["form_title"],
                    "summary_content": "\n".join(f["content_lines"][:35]),
                    "full_text": f"Văn bản: {full_title} (Số hiệu: {doc_id})\n{appendix_name}\nBiểu mẫu: {f['form_title']}\n" + "\n".join(f["content_lines"])
                } for f in forms] if forms else [],
                "content": "\n".join(appendix_lines)
            }
            appendices.append(appendix_entry)
            continue

        if not in_appendix:
            # Kiểm tra Chương
            m_chuong = re.match(r'^Chương\s+([IVXLCDM\d]+)\.?\s*(.*)$', line, re.IGNORECASE)
            if m_chuong:
                chuong_num = m_chuong.group(1)
                chuong_title = m_chuong.group(2).strip()
                if not chuong_title and i + 1 < total_lines:
                    next_l = lines[i+1]
                    if not re.match(r'^(Chương|Mục|Điều|PHỤ LỤC)\b', next_l, re.IGNORECASE):
                        chuong_title = next_l
                        i += 1
                current_chapter = f"Chương {chuong_num}: {chuong_title}".strip(": ")
                current_section = ""
                i += 1
                continue

            # Kiểm tra Mục
            m_muc = re.match(r'^Mục\s+(\d+)\.?\s*(.*)$', line, re.IGNORECASE)
            if m_muc:
                muc_num = m_muc.group(1)
                muc_title = m_muc.group(2).strip()
                if not muc_title and i + 1 < total_lines:
                    next_l = lines[i+1]
                    if not re.match(r'^(Chương|Mục|Điều|PHỤ LỤC)\b', next_l, re.IGNORECASE):
                        muc_title = next_l
                        i += 1
                current_section = f"Mục {muc_num}: {muc_title}".strip(": ")
                i += 1
                continue

            # Kiểm tra Điều
            m_dieu = re.match(r'^(Điều\s+\d+[\w]*)\.?\s*(.*)$', line, re.IGNORECASE)
            if m_dieu:
                dieu_num = m_dieu.group(1)
                dieu_title = m_dieu.group(2).strip()

                # Thu thập nội dung Điều
                article_lines = []
                i += 1
                while i < total_lines:
                    next_l = lines[i]
                    if (re.match(r'^Điều\s+\d+[\w]*\.?', next_l, re.IGNORECASE) or
                        re.match(r'^Chương\s+[IVXLCDM\d]+', next_l, re.IGNORECASE) or
                        re.match(r'^Mục\s+\d+', next_l, re.IGNORECASE) or
                        re.match(r'^(PHỤ LỤC|Phụ lục)\s*([IVXLCDM\d]*)', next_l, re.IGNORECASE) or
                        next_l.startswith("Nơi nhận:") or 
                        next_l.startswith("TM. CHÍNH PHỦ") or
                        next_l.startswith("TM. BỘ TÀI CHÍNH") or 
                        next_l.startswith("CHỦ TỊCH QUỐC HỘI")):
                        break
                    article_lines.append(next_l)
                    i += 1

                # Phân tích các Khoản và Điểm
                clauses = []
                current_clause = None
                intro_lines = []

                for al in article_lines:
                    # Kiểm tra Khoản (ví dụ "1. ...", "“1. ...", "5a. ...")
                    m_k = re.match(r'^[“\"\']?(\d+[a-z]?)\.\s+(.*)$', al)
                    if m_k:
                        if current_clause:
                            clauses.append(current_clause)
                        current_clause = {
                            "clause_number": m_k.group(1),
                            "content": m_k.group(2).strip('”"\''),
                            "points": []
                        }
                        continue

                    # Kiểm tra Điểm (ví dụ "a) ...", "“a) ...", "đ) ...")
                    m_d = re.match(r'^[“\"\']?([a-zđĐ\d]+)\)\s+(.*)$', al)
                    if m_d:
                        if current_clause:
                            current_clause["points"].append({
                                "point_id": m_d.group(1),
                                "content": m_d.group(2).strip('”"\'')
                            })
                        else:
                            intro_lines.append(al)
                        continue

                    # Dòng tiếp nối
                    if current_clause:
                        if current_clause["points"]:
                            current_clause["points"][-1]["content"] += " " + al.strip('”"\'')
                        else:
                            current_clause["content"] += " " + al.strip('”"\'')
                    else:
                        intro_lines.append(al)

                if current_clause:
                    clauses.append(current_clause)

                article_content = "\n".join(article_lines)
                
                # Tạo clean article_id (ví dụ: 59_2020_qh14_dieu_1)
                m_dnum = re.search(r'\d+[a-z]?', dieu_num, re.IGNORECASE)
                dnum_str = m_dnum.group(0).lower() if m_dnum else "x"
                clean_id = f"{clean_doc_prefix}_dieu_{dnum_str}"

                # Tạo full_text chuẩn cho RAG Chunk / Vector embedding / BM25
                full_text_parts = [
                    f"Văn bản: {full_title} (Số hiệu: {doc_id})",
                    f"Cơ quan ban hành: {issuing_body}"
                ]
                if current_chapter:
                    full_text_parts.append(f"Thuộc: {current_chapter}")
                if current_section:
                    full_text_parts.append(f"Mục: {current_section}")
                full_text_parts.append(f"{dieu_num}: {dieu_title}")
                full_text_parts.append(f"Nội dung:\n{article_content}")
                
                rag_full_text = "\n".join(full_text_parts)

                articles.append({
                    "article_id": clean_id,
                    "article_number": dieu_num,
                    "title": dieu_title,
                    "chapter": current_chapter if current_chapter else None,
                    "section": current_section if current_section else None,
                    "intro": "\n".join(intro_lines) if intro_lines else None,
                    "clauses": clauses,
                    "content": article_content,
                    "full_text": rag_full_text
                })
                continue

        i += 1

    # Trích xuất ngày hiệu lực nếu có ở điều cuối cùng
    for art in reversed(articles):
        if "hiệu lực" in art["title"].lower() or "thi hành" in art["title"].lower():
            m_eff = re.search(r'từ\s+ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})', art["content"], re.IGNORECASE)
            if m_eff:
                effective_date = f"{m_eff.group(1).zfill(2)}/{m_eff.group(2).zfill(2)}/{m_eff.group(3)}"
                break

    data = {
        "metadata": {
            "source_file": file_name,
            "document_id": doc_id,
            "document_type": doc_type,
            "title": full_title,
            "issuing_authority": issuing_body,
            "promulgation_date": promulgation_date if promulgation_date else None,
            "effective_date": effective_date if effective_date else None,
            "total_articles": len(articles),
            "total_appendices": len(appendices),
            "preamble": preamble
        },
        "articles": articles,
        "appendices": appendices
    }
    return data

def convert_all(input_dir, output_dir):
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    docx_files = sorted(input_path.glob("*.docx"))
    print(f"Bắt đầu chuyển đổi {len(docx_files)} file .docx từ {input_dir} sang {output_dir}...")

    for f in docx_files:
        json_data = parse_docx_to_json(str(f))
        out_file = output_path / f"{f.stem}.json"
        with open(out_file, "w", encoding="utf-8") as out:
            json.dump(json_data, out, ensure_ascii=False, indent=2)
        print(f" -> Đã tạo: {out_file.name} ({out_file.stat().st_size:,} bytes)")

    print("Hoàn tất chuyển đổi thành công!")

if __name__ == '__main__':
    default_input = Path(r"c:\DO_AN\Mini_project\RAG_chatbot\data\papers")
    default_output = default_input / "json_data"
    convert_all(default_input, default_output)
