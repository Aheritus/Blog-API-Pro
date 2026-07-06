"""
================================================================================
BLOG API - SISTEMA DE BLOG PROFISSIONAL
================================================================================
Versão: 1.0.0 - Código Completo Unificado

FUNCIONALIDADES:
✅ Autenticação JWT (Login/Register)
✅ CRUD de Usuários
✅ CRUD de Categorias
✅ CRUD de Posts com Slug
✅ CRUD de Comentários
✅ Sistema de Likes
✅ Dashboard com métricas
✅ Pesquisa de posts
✅ Documentação Swagger automática
✅ Banco SQLite (pronto para PostgreSQL)
✅ CORS configurado

COMO EXECUTAR:
1. pip install fastapi uvicorn sqlalchemy python-jose[cryptography] passlib[bcrypt] python-multipart pydantic pydantic-settings python-dotenv
2. python blog_api.py
3. Acesse: http://localhost:8000
4. Documentação: http://localhost:8000/docs
5. Credenciais: admin / admin123
================================================================================
"""

# ============================================================================
# IMPORTAÇÕES
# ============================================================================

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import JSONResponse

from sqlalchemy import (
    create_engine, Column, Integer, String, Text, DateTime,
    ForeignKey, Boolean, Table, func
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship
from sqlalchemy.sql import func

from pydantic import BaseModel, EmailStr, Field, ConfigDict
from pydantic_settings import BaseSettings

from typing import Optional, List
from datetime import datetime, timedelta
from enum import Enum as PyEnum
from jose import JWTError, jwt
from passlib.context import CryptContext
import uvicorn
import re
import os

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================

class Settings(BaseSettings):
    """Configurações da aplicação"""

    APP_NAME: str = "Blog API"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api/v1"

    SECRET_KEY: str = "sua-chave-secreta-aqui-mude-em-producao"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    DATABASE_URL: str = "sqlite:///./blog.db"

    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:8000",
    ]

    model_config = ConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

settings = Settings()

# ============================================================================
# BANCO DE DADOS
# ============================================================================

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ============================================================================
# MODELOS SQLALCHEMY
# ============================================================================

# Tabela de associação para likes
likes_table = Table(
    "likes",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id"), primary_key=True),
    Column("post_id", Integer, ForeignKey("posts.id"), primary_key=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now())
)

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    bio = Column(Text, nullable=True)
    avatar_url = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    posts = relationship("Post", back_populates="author", cascade="all, delete-orphan")
    comments = relationship("Comment", back_populates="author", cascade="all, delete-orphan")
    liked_posts = relationship("Post", secondary=likes_table, back_populates="liked_by")

class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, index=True, nullable=False)
    slug = Column(String(50), unique=True, index=True, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    posts = relationship("Post", back_populates="category")

class Post(Base):
    __tablename__ = "posts"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    slug = Column(String(200), unique=True, index=True, nullable=False)
    content = Column(Text, nullable=False)
    excerpt = Column(String(300), nullable=True)
    views = Column(Integer, default=0)
    is_published = Column(Boolean, default=False)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)

    author = relationship("User", back_populates="posts")
    category = relationship("Category", back_populates="posts")
    comments = relationship("Comment", back_populates="post", cascade="all, delete-orphan")
    liked_by = relationship("User", secondary=likes_table, back_populates="liked_posts")

class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True, index=True)
    content = Column(Text, nullable=False)
    is_approved = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False)

    author = relationship("User", back_populates="comments")
    post = relationship("Post", back_populates="comments")

# ============================================================================
# SCHEMAS PYDANTIC
# ============================================================================

# Usuários
class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    full_name: str = Field(..., min_length=3, max_length=100)
    bio: Optional[str] = None
    avatar_url: Optional[str] = None

class UserCreate(UserBase):
    password: str = Field(..., min_length=6)

class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=3, max_length=100)
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    password: Optional[str] = Field(None, min_length=6)

class UserResponse(UserBase):
    id: int
    is_active: bool
    is_admin: bool
    created_at: datetime
    updated_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)

class UserProfileResponse(UserResponse):
    posts_count: int = 0
    comments_count: int = 0
    likes_received: int = 0

# Categorias
class CategoryBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=50)
    description: Optional[str] = None

class CategoryCreate(CategoryBase):
    pass

class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=50)
    description: Optional[str] = None

class CategoryResponse(CategoryBase):
    id: int
    slug: str
    created_at: datetime
    posts_count: int = 0
    model_config = ConfigDict(from_attributes=True)

# Posts
class PostBase(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    content: str = Field(..., min_length=10)
    excerpt: Optional[str] = Field(None, max_length=300)
    category_id: Optional[int] = None
    is_published: bool = False

class PostCreate(PostBase):
    pass

class PostUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=200)
    content: Optional[str] = Field(None, min_length=10)
    excerpt: Optional[str] = Field(None, max_length=300)
    category_id: Optional[int] = None
    is_published: Optional[bool] = None

class PostResponse(PostBase):
    id: int
    slug: str
    views: int
    is_published: bool
    published_at: Optional[datetime]
    created_at: datetime
    updated_at: Optional[datetime]
    author: UserResponse
    category: Optional[CategoryResponse]
    comments_count: int = 0
    likes_count: int = 0
    is_liked_by_user: bool = False
    model_config = ConfigDict(from_attributes=True)

class PostDetailResponse(PostResponse):
    comments: List['CommentResponse'] = []

# Comentários
class CommentBase(BaseModel):
    content: str = Field(..., min_length=2, max_length=1000)

class CommentCreate(CommentBase):
    pass

class CommentUpdate(BaseModel):
    content: Optional[str] = Field(None, min_length=2, max_length=1000)

class CommentResponse(CommentBase):
    id: int
    is_approved: bool
    created_at: datetime
    updated_at: Optional[datetime]
    author: UserResponse
    post_id: int
    model_config = ConfigDict(from_attributes=True)

# Autenticação
class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

class LoginRequest(BaseModel):
    username: str
    password: str

class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6)

# ============================================================================
# AUTENTICAÇÃO
# ============================================================================

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_PREFIX}/auth/login")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido ou expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )

async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais inválidas",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.username == username, User.is_active == True).first()
    if user is None:
        raise credentials_exception
    return user

async def get_current_active_user(current_user: User = Depends(get_current_user)):
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Usuário inativo")
    return current_user

async def get_current_admin_user(current_user: User = Depends(get_current_active_user)):
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado. Necessário privilégios de administrador"
        )
    return current_user

def get_optional_user(token: Optional[str] = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        if token:
            payload = decode_token(token)
            username = payload.get("sub")
            if username:
                return db.query(User).filter(User.username == username, User.is_active == True).first()
    except:
        pass
    return None

# ============================================================================
# FUNÇÕES AUXILIARES
# ============================================================================

def slugify(text: str) -> str:
    """Converte texto para slug"""
    text = text.lower()
    text = re.sub(r'[^a-z0-9]+', '-', text)
    text = text.strip('-')
    return text

# ============================================================================
# APLICAÇÃO FASTAPI
# ============================================================================

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="""
    ## Blog API Profissional
    
    Uma API completa para um sistema de blog similar ao Medium.
    
    ### Funcionalidades
    - **Autenticação**: JWT
    - **Usuários**: Cadastro, login, perfil
    - **Posts**: CRUD com categorias
    - **Comentários**: CRUD com moderação
    - **Likes**: Curtir/descurtir posts
    - **Dashboard**: Métricas
    - **Pesquisa**: Busca por posts
    
    ### Credenciais Padrão
    - **Usuário**: admin
    - **Senha**: admin123
    """,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================================
# ROTAS DE AUTENTICAÇÃO
# ============================================================================

@app.post(f"{settings.API_PREFIX}/auth/register", response_model=UserResponse, status_code=201, tags=["Autenticação"])
async def register_user(user_data: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(
        (User.username == user_data.username) | (User.email == user_data.email)
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Usuário ou email já cadastrado")

    user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=get_password_hash(user_data.password),
        full_name=user_data.full_name,
        bio=user_data.bio,
        avatar_url=user_data.avatar_url
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@app.post(f"{settings.API_PREFIX}/auth/login", response_model=TokenResponse, tags=["Autenticação"])
async def login(login_data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == login_data.username).first()
    if not user or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário ou senha incorretos"
        )
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Usuário inativo")

    access_token = create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer", "user": user}

# ============================================================================
# ROTAS DE USUÁRIOS
# ============================================================================

@app.get(f"{settings.API_PREFIX}/users", response_model=List[UserResponse], tags=["Usuários"])
async def list_users(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user)
):
    query = db.query(User).filter(User.is_active == True)
    if search:
        query = query.filter(
            (User.username.contains(search)) |
            (User.full_name.contains(search)) |
            (User.email.contains(search))
        )
    return query.offset(skip).limit(limit).all()

@app.get(f"{settings.API_PREFIX}/users/me", response_model=UserProfileResponse, tags=["Usuários"])
async def get_my_profile(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    posts_count = db.query(Post).filter(Post.author_id == current_user.id).count()
    comments_count = db.query(Comment).filter(Comment.author_id == current_user.id).count()
    posts = db.query(Post).filter(Post.author_id == current_user.id).all()
    likes_received = sum(len(post.liked_by) for post in posts)

    return {
        **current_user.__dict__,
        "posts_count": posts_count,
        "comments_count": comments_count,
        "likes_received": likes_received
    }

@app.get(f"{settings.API_PREFIX}/users/{{user_id}}", response_model=UserProfileResponse, tags=["Usuários"])
async def get_user_profile(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    posts_count = db.query(Post).filter(Post.author_id == user.id).count()
    comments_count = db.query(Comment).filter(Comment.author_id == user.id).count()
    posts = db.query(Post).filter(Post.author_id == user.id).all()
    likes_received = sum(len(post.liked_by) for post in posts)

    return {
        **user.__dict__,
        "posts_count": posts_count,
        "comments_count": comments_count,
        "likes_received": likes_received
    }

@app.put(f"{settings.API_PREFIX}/users/me", response_model=UserResponse, tags=["Usuários"])
async def update_my_profile(
    user_data: UserUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    update_data = user_data.model_dump(exclude_unset=True)
    if "password" in update_data:
        update_data["hashed_password"] = get_password_hash(update_data.pop("password"))
    for key, value in update_data.items():
        setattr(current_user, key, value)
    db.commit()
    db.refresh(current_user)
    return current_user

@app.post(f"{settings.API_PREFIX}/users/me/change-password", tags=["Usuários"])
async def change_password(
    data: PasswordChange,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    if not verify_password(data.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Senha atual incorreta")
    current_user.hashed_password = get_password_hash(data.new_password)
    db.commit()
    return {"message": "Senha alterada com sucesso"}

@app.delete(f"{settings.API_PREFIX}/users/me", status_code=status.HTTP_204_NO_CONTENT, tags=["Usuários"])
async def delete_my_account(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    current_user.is_active = False
    db.commit()
    return None

# ============================================================================
# ROTAS DE CATEGORIAS
# ============================================================================

@app.get(f"{settings.API_PREFIX}/categories", response_model=List[CategoryResponse], tags=["Categorias"])
async def list_categories(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    categories = db.query(Category).offset(skip).limit(limit).all()
    result = []
    for category in categories:
        posts_count = db.query(Post).filter(Post.category_id == category.id).count()
        result.append({**category.__dict__, "posts_count": posts_count})
    return result

@app.get(f"{settings.API_PREFIX}/categories/{{category_id}}", response_model=CategoryResponse, tags=["Categorias"])
async def get_category(category_id: int, db: Session = Depends(get_db)):
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Categoria não encontrada")
    posts_count = db.query(Post).filter(Post.category_id == category.id).count()
    return {**category.__dict__, "posts_count": posts_count}

@app.post(f"{settings.API_PREFIX}/categories", response_model=CategoryResponse, status_code=201, tags=["Categorias"])
async def create_category(
    category_data: CategoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user)
):
    existing = db.query(Category).filter(
        (Category.name == category_data.name) |
        (Category.slug == slugify(category_data.name))
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Categoria já existe")

    category = Category(
        name=category_data.name,
        slug=slugify(category_data.name),
        description=category_data.description
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category

@app.put(f"{settings.API_PREFIX}/categories/{{category_id}}", response_model=CategoryResponse, tags=["Categorias"])
async def update_category(
    category_id: int,
    category_data: CategoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user)
):
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Categoria não encontrada")

    update_data = category_data.model_dump(exclude_unset=True)
    if "name" in update_data:
        update_data["slug"] = slugify(update_data["name"])
    for key, value in update_data.items():
        setattr(category, key, value)
    db.commit()
    db.refresh(category)
    posts_count = db.query(Post).filter(Post.category_id == category.id).count()
    return {**category.__dict__, "posts_count": posts_count}

@app.delete(f"{settings.API_PREFIX}/categories/{{category_id}}", status_code=status.HTTP_204_NO_CONTENT, tags=["Categorias"])
async def delete_category(category_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_admin_user)):
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Categoria não encontrada")
    db.delete(category)
    db.commit()
    return None

# ============================================================================
# ROTAS DE POSTS
# ============================================================================

@app.get(f"{settings.API_PREFIX}/posts", response_model=List[PostResponse], tags=["Posts"])
async def list_posts(
    skip: int = 0,
    limit: int = 20,
    category_id: Optional[int] = None,
    author_id: Optional[int] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user)
):
    query = db.query(Post).filter(Post.is_published == True)
    if category_id:
        query = query.filter(Post.category_id == category_id)
    if author_id:
        query = query.filter(Post.author_id == author_id)
    if search:
        query = query.filter((Post.title.contains(search)) | (Post.content.contains(search)))

    posts = query.order_by(Post.published_at.desc()).offset(skip).limit(limit).all()

    result = []
    for post in posts:
        comments_count = len(post.comments)
        likes_count = len(post.liked_by)
        is_liked = current_user and any(user.id == current_user.id for user in post.liked_by)
        result.append({
            **post.__dict__,
            "comments_count": comments_count,
            "likes_count": likes_count,
            "is_liked_by_user": is_liked
        })
    return result

@app.get(f"{settings.API_PREFIX}/posts/my-posts", response_model=List[PostResponse], tags=["Posts"])
async def get_my_posts(skip: int = 0, limit: int = 20, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    posts = db.query(Post).filter(Post.author_id == current_user.id).order_by(Post.created_at.desc()).offset(skip).limit(limit).all()
    result = []
    for post in posts:
        comments_count = len(post.comments)
        likes_count = len(post.liked_by)
        result.append({
            **post.__dict__,
            "comments_count": comments_count,
            "likes_count": likes_count,
            "is_liked_by_user": False
        })
    return result

@app.get(f"{settings.API_PREFIX}/posts/{{post_id}}", response_model=PostDetailResponse, tags=["Posts"])
async def get_post(post_id: int, db: Session = Depends(get_db), current_user: Optional[User] = Depends(get_optional_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post não encontrado")
    post.views += 1
    db.commit()

    is_liked = current_user and any(user.id == current_user.id for user in post.liked_by)
    comments_count = len(post.comments)
    likes_count = len(post.liked_by)

    return {
        **post.__dict__,
        "comments_count": comments_count,
        "likes_count": likes_count,
        "is_liked_by_user": is_liked,
        "comments": [
            {**comment.__dict__, "author": comment.author}
            for comment in post.comments
            if comment.is_approved
        ]
    }

@app.post(f"{settings.API_PREFIX}/posts", response_model=PostResponse, status_code=201, tags=["Posts"])
async def create_post(post_data: PostCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    if post_data.category_id:
        category = db.query(Category).filter(Category.id == post_data.category_id).first()
        if not category:
            raise HTTPException(status_code=404, detail="Categoria não encontrada")

    slug = slugify(post_data.title)
    existing = db.query(Post).filter(Post.slug == slug).first()
    if existing:
        slug = f"{slug}-{int(datetime.utcnow().timestamp())}"

    post = Post(
        title=post_data.title,
        slug=slug,
        content=post_data.content,
        excerpt=post_data.excerpt or post_data.content[:200],
        category_id=post_data.category_id,
        author_id=current_user.id,
        is_published=post_data.is_published,
        published_at=datetime.utcnow() if post_data.is_published else None
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    return post

@app.put(f"{settings.API_PREFIX}/posts/{{post_id}}", response_model=PostResponse, tags=["Posts"])
async def update_post(post_id: int, post_data: PostUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post não encontrado")
    if post.author_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Permissão negada")

    update_data = post_data.model_dump(exclude_unset=True)
    if "title" in update_data:
        update_data["slug"] = slugify(update_data["title"])
        existing = db.query(Post).filter(Post.slug == update_data["slug"], Post.id != post_id).first()
        if existing:
            update_data["slug"] = f"{update_data['slug']}-{int(datetime.utcnow().timestamp())}"
    if "is_published" in update_data and update_data["is_published"] and not post.is_published:
        update_data["published_at"] = datetime.utcnow()

    for key, value in update_data.items():
        setattr(post, key, value)
    db.commit()
    db.refresh(post)
    return post

@app.delete(f"{settings.API_PREFIX}/posts/{{post_id}}", status_code=status.HTTP_204_NO_CONTENT, tags=["Posts"])
async def delete_post(post_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post não encontrado")
    if post.author_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Permissão negada")
    db.delete(post)
    db.commit()
    return None

@app.post(f"{settings.API_PREFIX}/posts/{{post_id}}/like", tags=["Posts"])
async def like_post(post_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post não encontrado")
    if any(user.id == current_user.id for user in post.liked_by):
        raise HTTPException(status_code=400, detail="Você já curtiu este post")
    post.liked_by.append(current_user)
    db.commit()
    return {"message": "Post curtido com sucesso"}

@app.delete(f"{settings.API_PREFIX}/posts/{{post_id}}/like", tags=["Posts"])
async def unlike_post(post_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post não encontrado")
    post.liked_by.remove(current_user)
    db.commit()
    return {"message": "Curtida removida com sucesso"}

# ============================================================================
# ROTAS DE COMENTÁRIOS
# ============================================================================

@app.get(f"{settings.API_PREFIX}/comments/post/{{post_id}}", response_model=List[CommentResponse], tags=["Comentários"])
async def get_post_comments(post_id: int, skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post não encontrado")
    comments = db.query(Comment).filter(Comment.post_id == post_id, Comment.is_approved == True).order_by(Comment.created_at.desc()).offset(skip).limit(limit).all()
    return comments

@app.post(f"{settings.API_PREFIX}/comments", response_model=CommentResponse, status_code=201, tags=["Comentários"])
async def create_comment(
    comment_data: CommentCreate,
    post_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post não encontrado")
    comment = Comment(
        content=comment_data.content,
        author_id=current_user.id,
        post_id=post_id,
        is_approved=True
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment

@app.put(f"{settings.API_PREFIX}/comments/{{comment_id}}", response_model=CommentResponse, tags=["Comentários"])
async def update_comment(
    comment_id: int,
    comment_data: CommentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if not comment:
        raise HTTPException(status_code=404, detail="Comentário não encontrado")
    if comment.author_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Permissão negada")
    update_data = comment_data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(comment, key, value)
    db.commit()
    db.refresh(comment)
    return comment

@app.delete(f"{settings.API_PREFIX}/comments/{{comment_id}}", status_code=status.HTTP_204_NO_CONTENT, tags=["Comentários"])
async def delete_comment(comment_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if not comment:
        raise HTTPException(status_code=404, detail="Comentário não encontrado")
    if comment.author_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Permissão negada")
    db.delete(comment)
    db.commit()
    return None

@app.put(f"{settings.API_PREFIX}/comments/{{comment_id}}/approve", tags=["Comentários"])
async def approve_comment(comment_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_admin_user)):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if not comment:
        raise HTTPException(status_code=404, detail="Comentário não encontrado")
    comment.is_approved = True
    db.commit()
    return {"message": "Comentário aprovado com sucesso"}

# ============================================================================
# ROTAS DE DASHBOARD
# ============================================================================

@app.get(f"{settings.API_PREFIX}/dashboard", tags=["Dashboard"])
async def get_dashboard(db: Session = Depends(get_db), current_user: User = Depends(get_current_admin_user)):
    total_users = db.query(User).filter(User.is_active == True).count()
    total_posts = db.query(Post).count()
    total_comments = db.query(Comment).filter(Comment.is_approved == True).count()
    total_categories = db.query(Category).count()

    # Post mais curtido
    most_liked = db.query(
        Post,
        func.count(likes_table.c.user_id).label("likes_count")
    ).join(likes_table, Post.id == likes_table.c.post_id).group_by(Post.id).order_by(
        func.count(likes_table.c.user_id).desc()
    ).first()

    most_liked_post = None
    if most_liked:
        post, likes_count = most_liked
        most_liked_post = {"id": post.id, "title": post.title, "likes": likes_count}

    # Autor com mais publicações
    top_author = db.query(
        User,
        func.count(Post.id).label("posts_count")
    ).join(Post, User.id == Post.author_id).group_by(User.id).order_by(
        func.count(Post.id).desc()
    ).first()

    top_author_data = None
    if top_author:
        user, posts_count = top_author
        top_author_data = {"id": user.id, "username": user.username, "full_name": user.full_name, "posts": posts_count}

    # Categoria mais utilizada
    top_category = db.query(
        Category,
        func.count(Post.id).label("posts_count")
    ).join(Post, Category.id == Post.category_id).group_by(Category.id).order_by(
        func.count(Post.id).desc()
    ).first()

    top_category_data = None
    if top_category:
        category, posts_count = top_category
        top_category_data = {"id": category.id, "name": category.name, "posts": posts_count}

    recent_posts = db.query(Post).order_by(Post.created_at.desc()).limit(5).all()

    return {
        "total_users": total_users,
        "total_posts": total_posts,
        "total_comments": total_comments,
        "total_categories": total_categories,
        "most_liked_post": most_liked_post,
        "top_author": top_author_data,
        "top_category": top_category_data,
        "recent_posts": recent_posts
    }

# ============================================================================
# ROTAS RAIZ E HEALTH CHECK
# ============================================================================

@app.get("/", tags=["Página Inicial"])
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "redoc": "/redoc",
        "api_prefix": settings.API_PREFIX
    }

@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "timestamp": datetime.utcnow().isoformat()
    }

# ============================================================================
# INICIALIZAÇÃO DO BANCO DE DADOS
# ============================================================================

def init_database():
    """Cria as tabelas e um usuário admin padrão"""
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # Criar admin
        admin = db.query(User).filter(User.username == "admin").first()
        if not admin:
            admin_user = User(
                username="admin",
                email="admin@blog.com",
                hashed_password=get_password_hash("admin123"),
                full_name="Administrador do Blog",
                is_admin=True,
                is_active=True
            )
            db.add(admin_user)
            db.commit()
            print("✅ Usuário admin criado: admin / admin123")

        # Criar categorias de exemplo
        if db.query(Category).count() == 0:
            categories = [
                Category(name="Tecnologia", slug="tecnologia", description="Artigos sobre tecnologia"),
                Category(name="Python", slug="python", description="Tudo sobre Python"),
                Category(name="IA", slug="ia", description="Inteligência Artificial"),
                Category(name="Carreira", slug="carreira", description="Desenvolvimento profissional"),
                Category(name="Games", slug="games", description="Mundo dos games")
            ]
            db.add_all(categories)
            db.commit()
            print("✅ Categorias de exemplo criadas")

    except Exception as e:
        print(f"⚠️ Erro ao inicializar banco: {e}")
        db.rollback()
    finally:
        db.close()

# ============================================================================
# EXECUÇÃO
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print(f"📝 {settings.APP_NAME} v{settings.APP_VERSION}")
    print("=" * 70)

    print("\n📦 Inicializando banco de dados...")
    init_database()

    print("\n🌐 Iniciando servidor...")
    print(f"\n📌 Acesse: http://localhost:8000")
    print(f"📚 Documentação: http://localhost:8000/docs")
    print(f"📖 ReDoc: http://localhost:8000/redoc")
    print(f"\n🔑 Credenciais padrão:")
    print("   👤 Usuário: admin")
    print("   🔒 Senha: admin123")
    print("\n" + "=" * 70)
    print("✅ Servidor pronto para uso!")
    print("ℹ️  Pressione CTRL+C para parar")
    print("=" * 70 + "\n")

    uvicorn.run(
        "blog_api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )