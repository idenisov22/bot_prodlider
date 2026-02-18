from aiogram import F, Router, types
from aiogram.filters import Command, StateFilter, or_f
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State

from sqlalchemy.ext.asyncio import AsyncSession
from database.orm_query import (
    orm_change_banner_image,
    orm_get_categories,
    orm_add_product,
    orm_delete_product,
    orm_get_info_pages,
    orm_get_product,
    orm_get_products,
    orm_update_product,
)

from filters.chat_filter import ChatTypeFilter, IsAdmin
from kbds.inline import get_callback_btns
from kbds.reply import get_keyboard

admin_router = Router()
admin_router.message.filter(ChatTypeFilter(['private']), IsAdmin())

ADMIN_KB = get_keyboard(
    "Добавить продукцию",
    "Список продукции",
    "Добавить/Изменить баннер",
    placeholder="Выберите действие",
    sizes=(2,),
)

KB = get_keyboard(
    'Отмена',
    'Назад',
    placeholder="Выберите действие",
    sizes=(2,),
)


@admin_router.message(Command("admin"))
async def admin(message: types.Message):
    await message.answer("Что хотите сделать?", reply_markup=ADMIN_KB)


@admin_router.message(F.text == "Список продукции")
async def admin_features(message: types.Message, session: AsyncSession):
    categories = await orm_get_categories(session)
    btns = {category.name: f'category_{category.id}' for category in categories}
    await message.answer("Выберите категорию продукции", reply_markup=get_callback_btns(btns=btns))


@admin_router.callback_query(F.data.startswith('category_'))
async def starring_at_product(callback: types.CallbackQuery, session: AsyncSession):
    category_id = callback.data.split('_')[-1]
    for product in await orm_get_products(session, int(category_id)):
        await callback.message.answer_photo(
            product.image,
            caption=f"Наименование продукции: {product.name}\n"
                    f"Описание: {product.description}\n"
                    f"Стоимость: {round(product.price, 2)} рублей",
            reply_markup=get_callback_btns(
                btns={
                    "Удалить": f"delete_{product.id}",
                    "Изменить": f"change_{product.id}",
                },
                sizes=(2,)
            ),
        )
    await callback.answer()


@admin_router.callback_query(F.data.startswith('delete_'))
async def delete_product(callback: types.CallbackQuery, session: AsyncSession):
    id_product = callback.data.split('_')[-1]
    await orm_delete_product(session, int(id_product))
    await callback.answer("Выбранная продукция удалена")
    await callback.message.answer("Выбранная продукция удалена!")


class AddBanner(StatesGroup):
    image = State()


@admin_router.message(StateFilter(None), F.text == 'Добавить/Изменить баннер')
async def add_image2(message: types.Message, state: FSMContext, session: AsyncSession):
    pages_names = [page.name for page in await orm_get_info_pages(session)]
    await message.answer(f"Отправьте фото баннера.\nВ описании укажите для какой страницы:\
                         \n{', '.join(pages_names)}")
    await state.set_state(AddBanner.image)


@admin_router.message(AddBanner.image, F.photo)
async def add_banner(message: types.Message, state: FSMContext, session: AsyncSession):
    image_id = message.photo[-1].file_id
    for_page = message.caption.strip()
    pages_names = [page.name for page in await orm_get_info_pages(session)]
    if for_page not in pages_names:
        await message.answer(f"Введите нормальное название страницы, например:\
                         \n{', '.join(pages_names)}")
        return
    await orm_change_banner_image(session, for_page, image_id, )
    await message.answer("Баннер добавлен/изменен.")
    await state.clear()


@admin_router.message(AddBanner.image)
async def add_banner2(message: types.Message, state: FSMContext):
    await message.answer("Отправьте фото баннера или нажмите кнопку отмена")


class AddProduct(StatesGroup):
    name = State()
    description = State()
    category = State()
    price = State()
    image = State()

    update_product = None

    texts = {
        "AddProduct:name": "Заново введите название продукции:",
        "AddProduct:description": "Заново введите описание продукции:",
        "AddProduct:category": "Заново выберите категорию для продукции:",
        "AddProduct:price": "Заново введите стоимость продукции:",
        "AddProduct:image": "Данный шаг последний",
    }


@admin_router.callback_query(StateFilter(None), F.data.startswith('update_'))
async def update_product(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    id_product = callback.data.split('_')[-1]
    product_for_update = await orm_get_product(session, int(id_product))

    AddProduct.update_product = product_for_update

    await callback.answer()
    await callback.message.answer("Введите название продукции", reply_markup=types.ReplyKeyboardRemove())
    await state.set_state(AddProduct.name)


@admin_router.message(StateFilter(None), F.text == "Добавить продукцию")
async def add_product(message: types.Message, state: FSMContext):
    await message.answer(
        "Введите название продукции", reply_markup=types.ReplyKeyboardRemove()
    )
    await state.set_state(AddProduct.name)


@admin_router.message(StateFilter('*'), Command("отмена"))
@admin_router.message(StateFilter('*'), F.text.casefold() == "отмена")
async def cancel_handler(message: types.Message, state: FSMContext) -> None:
    current_state = await state.get_state()
    if current_state is None:
        return

    if AddProduct.update_product:
        AddProduct.update_product = None

    await state.clear()
    await message.answer("Действия отменены", reply_markup=ADMIN_KB)


@admin_router.message(StateFilter('*'), Command("назад"))
@admin_router.message(StateFilter('*'), F.text.casefold() == "назад")
async def cancel_handler(message: types.Message, state: FSMContext) -> None:
    current_state = await state.get_state()
    if current_state == AddProduct.name:
        await message.answer(
            "Извините, я не могу вернутся назад. Введите название продукции или введите команду 'отмена'")
        return

    previous = None
    for step in AddProduct.__all_states__:
        if step.state == current_state:
            await state.set_state(previous)
            await message.answer(f"Вы вернулись к прошлому шагу \n{AddProduct.texts[previous.state]}")
            return
        previous = step


@admin_router.message(AddProduct.name, F.text)
async def add_name(message: types.Message, state: FSMContext):
    if message.text == '.' and AddProduct.update_product:
        await state.update_data(name=AddProduct.update_product.name)
    else:
        if 3 >= len(message.text) >= 100:
            await message.answer("Название товара не должно превышать 100 символов. \n Введите, пожалуйста, заново")
            return

        await state.update_data(name=message.text)

    await message.answer("Введите описание продукции", reply_markup=KB)
    await state.set_state(AddProduct.description)


@admin_router.message(AddProduct.name)
async def add_name2(message: types.Message, state: FSMContext):
    await message.answer(f"Вы ввели недопустимые данные.\nПожалуйста, введите название продукции")


@admin_router.message(AddProduct.description, F.text)
async def add_description(message: types.Message, state: FSMContext, session: AsyncSession):
    if message.text == '.' and AddProduct.update_product:
        await state.update_data(description=AddProduct.update_product.description)
    else:
        if 4 >= len(message.text):
            await message.answer("Слишком короткое описание. \n Введите заново")
            return
        await state.update_data(description=message.text)

    categories = await orm_get_categories(session)
    btns = {category.name: str(category.id) for category in categories}
    await message.answer("Выберите категорию", reply_markup=get_callback_btns(btns=btns))
    await state.set_state(AddProduct.category)


@admin_router.message(AddProduct.description)
async def add_description2(message: types.Message, state: FSMContext):
    await message.answer(f"Вы ввели недопустимые данные.\nПожалуйста, введите описание продукции")


@admin_router.callback_query(AddProduct.category)
async def category_choice(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    if int(callback.data) in [category.id for category in await orm_get_categories(session)]:
        await callback.answer()
        await state.update_data(category=callback.data)
        await callback.message.answer('Теперь введите цену товара.', reply_markup=KB)
        await state.set_state(AddProduct.price)
    else:
        await callback.message.answer('Выберите категорию из кнопок')
        await callback.answer()


@admin_router.message(AddProduct.category)
async def category_choice2(message: types.Message, state: FSMContext):
    await message.answer("'Выберите катеорию из кнопок'")


@admin_router.message(AddProduct.price, F.text)
async def add_price(message: types.Message, state: FSMContext):
    if message.text == '.' and AddProduct.update_product:
        await state.update_data(price=AddProduct.update_product.price)
    else:
        try:
            float(message.text)
        except ValueError:
            await message.answer("Введите корректное значение цены")
            return

        await state.update_data(price=message.text)

    await message.answer("Загрузите изображение товара", reply_markup=KB)
    await state.set_state(AddProduct.image)


@admin_router.message(AddProduct.price)
async def add_price2(message: types.Message, state: FSMContext):
    await message.answer("Вы ввели не допустимые данные, введите стоимость товара")


@admin_router.message(AddProduct.image, or_f(F.photo, F.text == '.'))
async def add_image(message: types.Message, state: FSMContext, session: AsyncSession):
    if message.text and message.text == '.' and AddProduct.update_product:
        await state.update_data(image=AddProduct.update_product.image)
    elif message.photo:
        await state.update_data(image=message.photo[-1].file_id)
    else:
        await message.answer("Отправьте фотографию продукции")
        return

    data = await state.get_data()
    try:
        if AddProduct.update_product:
            await orm_update_product(session, AddProduct.update_product.id, data)
        else:
            await orm_add_product(session, data)

        await message.answer("Продукция добавлена/изменена", reply_markup=ADMIN_KB)
        await state.clear()

    except Exception as e:
        await message.answer(f"Ошибка: \n{str(e)}\nОбратись к специалисту для решения данной проблемы",
                             reply_markup=ADMIN_KB, )
        await state.clear()

    AddProduct.update_product = None


@admin_router.message(AddProduct.image)
async def add_image2(message: types.Message, state: FSMContext):
    await message.answer("Прикрепите фотографию продукции")
