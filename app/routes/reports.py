import io
from datetime import datetime, date
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func, and_, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, role_required
from app.models.company import Employee, UserRole
from app.models.warehouse import Material, Stock, MaterialTransaction

router = APIRouter(prefix="/reports", tags=["Отчетность и выгрузки"])

@router.get("/monthly-stock")
async def export_monthly_report(
    year: int = None,
    month: int = None,
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT])),
    db: AsyncSession = Depends(get_db), 
):
    """
    Формирование оборотно-сальдовой ведомости (ОСВ) по ТМЦ за указанный месяц в формате Excel.
    Доступно только Администраторам и Бухгалтерам. Учитывает все виды движений (включая перемещения).
    """
    # 1. Определяем границы временного периода (по умолчанию - текущий месяц)
    today = date.today()
    target_year = year or today.year
    target_month = month or today.month
    
    start_date = datetime(target_year, target_month, 1)
    if target_month == 12:
        end_date = datetime(target_year + 1, 1, 1)
    else:
        end_date = datetime(target_year, target_month + 1, 1)

    # 2. Запрашиваем текущие остатки всех материалов в системе (агрегация со всех складов)
    stock_stmt = (
        select(
            Material.id.label("material_id"),
            Material.name.label("name"),
            func.coalesce(func.sum(Stock.amount), 0).label("current_balance")
        )
        .select_from(Material)
        .join(Stock, Stock.material_id == Material.id, isouter=True)
        .group_by(Material.id, Material.name)
    )
    stock_res = await db.execute(stock_stmt)
    stocks_data = {row.material_id: {"name": row.name, "current": float(row.current_balance)} for row in stock_res.all()}

    if not stocks_data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нет данных по остаткам ТМЦ для формирования отчета")

    # 3. Собираем обороты (Приход / Расход) за ЦЕЛЕВОЙ период с учетом перемещений
    turnover_stmt = (
        select(
            MaterialTransaction.material_id,
            func.coalesce(func.sum(case(
                (MaterialTransaction.type.in_(["arrival", "transfer_in"]), MaterialTransaction.quantity), 
                else_=0
            )), 0).label("period_arrival"),
            func.coalesce(func.sum(case(
                (MaterialTransaction.type.in_(["write_off", "transfer_out"]), MaterialTransaction.quantity), 
                else_=0
            )), 0).label("period_departure")
        )
        .where(and_(MaterialTransaction.created_at >= start_date, MaterialTransaction.created_at < end_date))
        .group_by(MaterialTransaction.material_id)
    )
    turnover_res = await db.execute(turnover_stmt)
    turnovers = {row.material_id: {"arrival": float(row.period_arrival), "departure": float(row.period_departure)} for row in turnover_res.all()}
    
# 4. Собираем ВСЕ обороты, которые произошли ПОСЛЕ окончания целевого периода
    # Расширяем условия case, чтобы межскладские перемещения (transfer_in/out) не искажали ретроспективу
    future_stmt = (
        select(
            MaterialTransaction.material_id,
            func.coalesce(func.sum(case(
                (MaterialTransaction.type.in_(["arrival", "transfer_in"]), MaterialTransaction.quantity), 
                else_=0
            )), 0).label("future_arrival"),
            func.coalesce(func.sum(case(
                (MaterialTransaction.type.in_(["write_off", "transfer_out"]), MaterialTransaction.quantity), 
                else_=0
            )), 0).label("future_departure")
        )
        .where(MaterialTransaction.created_at >= end_date)
        .group_by(MaterialTransaction.material_id)
    )
    future_res = await db.execute(future_stmt)
    futures = {row.material_id: {"arrival": float(row.future_arrival), "departure": float(row.future_departure)} for row in future_res.all()}

    # 5. Сведение данных и расчет ОСВ по формуле ретроспективы
    report_rows = []
    for mat_id, info in stocks_data.items():
        curr = info["current"]
        
        # Обороты после целевого периода
        f_arr = futures.get(mat_id, {}).get("arrival", 0.0)
        f_dep = futures.get(mat_id, {}).get("departure", 0.0)
        
        # Обороты внутри целевого периода
        p_arr = turnovers.get(mat_id, {}).get("arrival", 0.0)
        p_dep = turnovers.get(mat_id, {}).get("departure", 0.0)
        
        # Математический расчет балансов: отматываем время назад от текущей точки
        balance_end = curr - f_arr + f_dep
        balance_start = balance_end - p_arr + p_dep
        
        # Включаем в ведомость только позиции с ненулевым балансом или активным движением
        if balance_start != 0 or p_arr != 0 or p_dep != 0 or balance_end != 0:
            report_rows.append({
                "ID ТМЦ": mat_id,
                "Наименование ТМЦ": info["name"],
                "Остаток на начало периода": balance_start,
                "Поступило (Приход)": p_arr,
                "Списано (Расход)": p_dep,
                "Остаток на конец периода": balance_end
            })

    # 6. Формирование Excel-файла в памяти сервера
    df = pd.DataFrame(report_rows)
    output = io.BytesIO()
    
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="ОСВ ТМЦ")
        
        # Автоматическая настройка ширины столбцов под размер текста
        workbook = writer.book
        worksheet = writer.sheets["ОСВ ТМЦ"]
        for col in worksheet.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = col[0].column_letter
            worksheet.column_dimensions[col_letter].width = max(max_len + 3, 12)

    output.seek(0)

    # Имя файла на скачивание (например: Turnover_Balance_Sheet_2026_06.xlsx)
    filename = f"Turnover_Balance_Sheet_{target_year}_{target_month:02d}.xlsx"
    headers = {"Content-Disposition": f"attachment; filename={filename}"}
    
    return StreamingResponse(
        output, 
        headers=headers, 
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )